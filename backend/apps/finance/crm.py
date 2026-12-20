from decimal import Decimal

from django.shortcuts import get_object_or_404
from rest_framework import serializers as s
from rest_framework.decorators import action

from apps.common.commands import CommandViewSet, command, locked, require
from apps.common.orders import SalesSerializer, save_draft
from apps.common.services import next_number
from apps.partners.models import Customer
from apps.work.models import Project

from .models import Expense, Lead, Quote, QuoteLine
from .services import journal, today


class FollowUp(s.Serializer):
    notes = s.CharField(max_length=500)
    follow_up = s.DateField(required=False)


class LeadInput(s.Serializer):
    source = s.CharField(max_length=100, required=False)
    follow_up = s.DateField(required=False)
    name = s.CharField(max_length=150)
    address = s.CharField(max_length=300, required=False, allow_blank=True)


class LeadSerializer(s.ModelSerializer):
    owner = s.CharField(source="owner.username", default="")

    class Meta:
        model = Lead
        fields = (
            "id",
            "name",
            "address",
            "customer",
            "source",
            "stage",
            "owner",
            "follow_up",
            "notes",
        )


class LeadView(CommandViewSet):
    queryset = Lead.objects.select_related("owner")
    serializer_class = LeadSerializer
    allowed_roles = write_roles = ("sales",)
    search_fields = ("name",)

    @command(LeadInput, True)
    def create(self, request, company_id):
        return self.run(
            LeadInput,
            lambda **data: Lead.objects.create(
                company_id=company_id, owner=request.user, **data
            ),
        )

    @command()
    @action(detail=True, methods=["post"])
    def convert(self, request, company_id, pk):
        def apply():
            lead = locked(Lead, company_id, pk)
            require(
                not lead.customer_id and lead.stage != "lost",
                "Lead already converted or lost.",
            )
            lead.stage = "won"
            lead.follow_up = None
            lead.customer, _ = Customer.objects.get_or_create(
                company_id=company_id,
                name=lead.name,
                defaults={"address": lead.address},
            )
            require(lead.customer.active, "Customer is archived.")
            lead.save()
            return lead.customer

        return self.run(None, apply)

    def update_stage(self):
        def apply(notes, follow_up=None):
            lead = locked(Lead, self.kwargs["company_id"], self.kwargs["pk"])
            require(not lead.customer_id and lead.stage != "lost", "Lead is closed.")
            lead.stage = "lost" if self.action == "lose" else "opportunity"
            lead.follow_up = None if lead.stage == "lost" else follow_up
            lead.notes += f"{today()} {self.request.user.username}: {notes}\n"
            lead.save()
            return lead

        return self.run(FollowUp, apply)

    @command(FollowUp)
    @action(detail=True, methods=["post"])
    def follow(self, request, **kwargs):
        return self.update_stage()

    @command(FollowUp)
    @action(detail=True, methods=["post"])
    def lose(self, request, **kwargs):
        return self.update_stage()


class QuoteInput(SalesSerializer):
    expires = s.DateField()


class QuoteLineSerializer(s.ModelSerializer):
    sku = s.CharField(source="variant.sku")

    class Meta:
        model = QuoteLine
        fields = ("sku", "quantity", "unit_price")


class QuoteSerializer(s.ModelSerializer):
    lines = QuoteLineSerializer(many=True)
    party = s.CharField(source="customer.name")

    class Meta:
        model = Quote
        fields = ("id", "number", "party", "expires", "approved", "order", "lines")


class QuoteView(CommandViewSet):
    queryset = Quote.objects.select_related("customer").prefetch_related(
        "lines__variant"
    )
    serializer_class = QuoteSerializer
    allowed_roles = write_roles = ("sales",)
    search_fields = ("number", "customer__name")

    def roles_for_action(self):
        return () if self.action == "approve" else super().roles_for_action()

    @command(QuoteInput, True)
    def create(self, request, company_id):
        def apply(lines, **data):
            require(data["expires"] >= today(), "Quote has expired.")
            quote = Quote.objects.create(
                company_id=company_id,
                actor=request.user,
                number=next_number(company_id, "QT"),
                **data,
            )
            for line in lines:
                QuoteLine.objects.create(company_id=company_id, quote=quote, **line)
            return quote

        return self.run(QuoteInput, apply)

    @command()
    @action(detail=True, methods=["post"])
    def approve(self, request, company_id, pk):
        def apply():
            quote = locked(Quote, company_id, pk)
            require(
                not quote.approved and quote.expires >= today(),
                "Quote already approved or expired.",
            )
            quote.approved = True
            quote.save()
            return quote

        return self.run(None, apply)

    @command()
    @action(detail=True, methods=["post"])
    def convert(self, request, company_id, pk):
        def apply():
            quote = locked(Quote, company_id, pk)
            require(
                quote.approved and not quote.order_id and quote.expires >= today(),
                "Quote must be approved, current and unused.",
            )
            data = {
                "customer": quote.customer_id,
                "warehouse": quote.warehouse_id,
                "lines": list(quote.lines.values("variant", "quantity", "unit_price")),
            }
            form = SalesSerializer(data=data, context=self.get_serializer_context())
            form.is_valid(raise_exception=True)
            quote.order = save_draft(
                company_id, request.user, form.validated_data, False
            )
            quote.save()
            return quote.order

        return self.run(None, apply)


class ExpenseInput(s.Serializer):
    category = s.CharField(max_length=80, default="General")
    description = s.CharField(max_length=240)
    amount = s.DecimalField(max_digits=18, decimal_places=2, min_value=Decimal("0.01"))
    project = s.IntegerField(required=False, min_value=1)


class ExpenseSerializer(s.ModelSerializer):
    class Meta:
        model = Expense
        fields = (
            "id",
            "number",
            "description",
            "category",
            "period",
            "amount",
            "project",
            "actor",
            "status",
            "reviewer",
        )


class ExpenseView(CommandViewSet):
    queryset = Expense.objects.all()
    serializer_class = ExpenseSerializer
    allowed_roles = write_roles = (
        "accountant",
        "sales",
        "warehouse",
        "employee",
        "manager",
        "hr",
    )
    search_fields = ("number", "description")

    def roles_for_action(self):
        if self.action in ("approve", "reject", "reimburse"):
            return ("accountant",)
        return super().roles_for_action()

    def get_queryset(self):
        rows = super().get_queryset()
        if getattr(self, "role", "owner") in ("owner", "accountant"):
            return rows
        return rows.filter(actor=self.request.user)

    @command(ExpenseInput, True)
    def create(self, request, company_id):
        def apply(project=None, **data):
            if project:
                projects = Project.objects.filter(company_id=company_id)
                if self.role != "owner":
                    projects = projects.filter(members=request.user)
                get_object_or_404(projects, pk=project)
            return Expense.objects.create(
                company_id=company_id,
                actor=request.user,
                project_id=project,
                number=next_number(company_id, "EXP"),
                **data,
            )

        return self.run(ExpenseInput, apply)

    def decide(self):
        def apply():
            expense = locked(Expense, self.kwargs["company_id"], self.kwargs["pk"])
            actor = self.request.user
            require(
                expense.actor_id != actor.pk, "Cannot approve or pay your own expense."
            )
            if self.action == "reimburse":
                require(
                    expense.status == "approved", "Only approved expenses can be paid."
                )
                journal(
                    expense.company_id,
                    actor,
                    expense.number + " paid",
                    "Expense payable",
                    "Bank",
                    expense.amount,
                )
                expense.status = "paid"
            else:
                require(expense.status == "submitted", "Already reviewed.")
                expense.reviewer = actor
                expense.status = "rejected"
                if self.action == "approve":
                    from .controls import check_budget

                    check_budget(expense)
                    expense.status = "approved"
                    journal(
                        expense.company_id,
                        actor,
                        expense.number,
                        "Expenses",
                        "Expense payable",
                        expense.amount,
                    )
            expense.save()
            return expense

        return self.run(None, apply)

    @command()
    @action(detail=True, methods=["post"])
    def approve(self, request, **kwargs):
        return self.decide()

    @command()
    @action(detail=True, methods=["post"])
    def reject(self, request, **kwargs):
        return self.decide()

    @command()
    @action(detail=True, methods=["post"])
    def reimburse(self, request, **kwargs):
        return self.decide()
