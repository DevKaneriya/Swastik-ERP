from datetime import timedelta

from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import serializers as s
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.models import User
from apps.accounts.views import PublicAuth
from apps.common.commands import CommandViewSet, command, require
from apps.common.models import AuditEvent
from apps.common.views import CompanyViewSet
from apps.reporting.exports import export

from .models import Branch, Company, Invitation, Membership, Policy


class Grant(s.Serializer):
    role = s.ChoiceField(choices=Membership.Role.choices)
    branch = s.IntegerField(required=False, allow_null=True, min_value=1)

    def validate(self, data):
        if data.get("branch"):
            if data["role"] not in ("sales", "warehouse"):
                raise s.ValidationError(
                    "Branch restrictions are for sales and warehouse roles."
                )
            data["branch"] = get_object_or_404(
                Branch, company_id=self.context["company_id"], pk=data["branch"]
            )
        else:
            data["branch"] = None
        return data


class MemberForm(Grant):
    hr_access = s.BooleanField(default=False)
    active = s.BooleanField()


class MemberRow(s.ModelSerializer):
    username = s.CharField(source="user.username")
    location = s.CharField(source="branch.name", default="All")

    class Meta:
        model = Membership
        fields = ("id", "username", "role", "location", "branch", "hr_access", "active")


class Members(CompanyViewSet):
    queryset = Membership.objects.select_related("user", "branch")
    serializer_class = MemberRow
    search_fields = ("user__username", "role")

    @extend_schema(request=MemberForm, responses=MemberRow)
    @action(detail=True, methods=["post"])
    def change(self, request, company_id, pk):
        form = MemberForm(data=request.data, context=self.get_serializer_context())
        form.is_valid(raise_exception=True)
        Company.objects.select_for_update().get(pk=company_id)
        get_object_or_404(
            Membership,
            user=request.user,
            company_id=company_id,
            active=True,
            role="owner",
        )
        member = self.get_object()
        if (
            member.user == request.user
            and form.validated_data["hr_access"]
            and not member.hr_access
        ):
            raise s.ValidationError("Another owner must grant your HR access.")
        for key, value in form.validated_data.items():
            setattr(member, key, value)
        member.save()
        require(
            Membership.objects.filter(
                company_id=company_id, role="owner", active=True, user__is_active=True
            ).exists(),
            "Keep at least one active owner.",
        )
        return Response(self.get_serializer(member).data)


class InviteForm(Grant):
    username = s.RegexField(r"^[\w.@+-]+$", max_length=150)


class InviteRow(s.ModelSerializer):
    class Meta:
        model = Invitation
        fields = ("id", "username", "role", "branch", "expires", "used", "revoked")


class Invitations(CompanyViewSet):
    queryset = Invitation.objects.all()
    serializer_class = InviteRow
    search_fields = ("username",)

    @extend_schema(request=InviteForm, responses={201: OpenApiTypes.OBJECT})
    def create(self, request, company_id):
        form = InviteForm(data=request.data, context=self.get_serializer_context())
        form.is_valid(raise_exception=True)
        data = form.validated_data
        require(
            not Membership.objects.filter(
                company_id=company_id, user__username=data["username"]
            ).exists(),
            "Manage the existing membership instead.",
        )
        row = Invitation.objects.create(
            company_id=company_id,
            created_by=request.user,
            expires=timezone.now() + timedelta(hours=48),
            **data,
        )
        return Response(
            {"id": row.pk, "code": signing.dumps(row.pk, salt="company-invite")},
            status=201,
        )

    @extend_schema(request=None, responses=InviteRow)
    @action(detail=True, methods=["post"])
    def revoke(self, request, company_id, pk):
        row = get_object_or_404(
            Invitation.objects.select_for_update(), company_id=company_id, pk=pk
        )
        require(not row.used, "Membership already created.")
        row.revoked = True
        row.save()
        return Response(self.get_serializer(row).data)


class AcceptForm(s.Serializer):
    code = s.CharField(max_length=256)
    password = s.CharField(max_length=256, trim_whitespace=False, write_only=True)


class Accept(PublicAuth):
    @extend_schema(request=AcceptForm, responses=OpenApiTypes.OBJECT)
    @transaction.atomic
    def post(self, request):
        form = AcceptForm(data=request.data)
        form.is_valid(raise_exception=True)
        try:
            pk = signing.loads(
                form.validated_data["code"], salt="company-invite", max_age=172800
            )
        except signing.BadSignature as exc:
            raise s.ValidationError("Invalid or expired invitation.") from exc
        row = get_object_or_404(
            Invitation.objects.select_for_update(),
            pk=pk,
            used=False,
            revoked=False,
            expires__gt=timezone.now(),
        )
        require(
            Membership.objects.filter(
                company=row.company,
                user=row.created_by,
                active=True,
                role="owner",
                user__is_active=True,
            ).exists(),
            "Inviting owner is no longer active.",
        )
        password = form.validated_data["password"]
        user, new = User.objects.select_for_update().get_or_create(
            username=row.username
        )
        if new:
            from django.core.exceptions import ValidationError

            try:
                validate_password(password, user)
            except ValidationError as exc:
                raise s.ValidationError(exc.messages) from exc
            user.set_password(password)
            user.save()
        else:
            require(
                user.is_active and user.check_password(password),
                "Use the existing account password.",
            )
        _, created = Membership.objects.get_or_create(
            company=row.company,
            user=user,
            defaults={"role": row.role, "branch": row.branch},
        )
        require(created, "Membership already exists.")
        row.used = True
        row.save()
        AuditEvent.objects.create(
            company=row.company,
            actor=user,
            action="invite.accept",
            record=str(row.pk),
            request_id=request.request_id,
        )
        return Response({"username": user.username})


class EventRow(s.ModelSerializer):
    username = s.CharField(source="actor.username")

    class Meta:
        model = AuditEvent
        fields = (
            "id",
            "created_at",
            "username",
            "action",
            "record",
            "fields",
            "reason",
            "request_id",
        )


class Events(CompanyViewSet):
    queryset = AuditEvent.objects.select_related("actor")
    serializer_class = EventRow
    search_fields = ("actor__username", "action", "record", "request_id", "reason")

    @extend_schema(responses={(200, "text/csv"): OpenApiTypes.STR})
    @action(detail=False, methods=["get"])
    def export(self, request, company_id):
        rows = self.get_serializer(
            self.filter_queryset(self.get_queryset()), many=True
        ).data
        return export({"results": rows, "message": "No events"}, "audit", "csv")


class PolicyInput(s.Serializer):
    effective = s.DateField()
    address = s.CharField(max_length=300)
    registration = s.CharField(max_length=80, required=False)
    invoice_footer = s.CharField(max_length=240, required=False)
    tax_label = s.CharField(max_length=40, default="Tax")
    tax_rate = s.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, max_value=100, default=0
    )
    withholding_label = s.CharField(max_length=60, default="Withholding")
    withholding_rate = s.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, max_value=100, default=0
    )


class PolicyRow(s.ModelSerializer):
    class Meta:
        model = Policy
        fields = (
            "id",
            "effective",
            "address",
            "registration",
            "invoice_footer",
            "tax_label",
            "tax_rate",
            "withholding_label",
            "withholding_rate",
        )


class Policies(CommandViewSet):
    queryset = Policy.objects.all()
    serializer_class = PolicyRow
    allowed_roles = ("accountant", "hr")
    search_fields = ("registration", "address")

    @command(PolicyInput, True)
    def create(self, request, company_id):
        return self.run(
            PolicyInput,
            lambda **data: Policy.objects.create(company_id=company_id, **data),
        )
