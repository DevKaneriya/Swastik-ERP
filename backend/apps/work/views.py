import base64
import binascii
import csv
from decimal import Decimal

from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import serializers as s
from rest_framework.decorators import action

from apps.common.commands import CommandViewSet, command
from apps.common.views import CompanyViewSet
from apps.finance.services import money
from apps.partners.models import Customer

from . import services as ops
from .models import (
    Attachment,
    Milestone,
    Notification,
    Project,
    ReminderPreference,
    Task,
    Ticket,
    TicketMessage,
    TimeEntry,
)


class TeamView(CommandViewSet):
    allowed_roles = write_roles = (
        "manager",
        "employee",
        "sales",
        "warehouse",
        "accountant",
        "hr",
    )


class ClientName(s.ModelSerializer):
    class Meta:
        model = Customer
        fields = ("id", "name")


class ProjectClients(CompanyViewSet):
    allowed_roles = ("manager",)
    queryset = Customer.objects.filter(active=True)
    serializer_class = ClientName
    search_fields = ("name",)


class ProjectInput(s.Serializer):
    client = s.IntegerField(min_value=1, required=False)
    due = s.DateField(required=False)
    name = s.CharField(max_length=150)
    budget = s.DecimalField(max_digits=18, decimal_places=2, min_value=0)
    members = s.CharField(max_length=1500, required=False, allow_blank=True)


class ProjectSerializer(s.ModelSerializer):
    progress = s.SerializerMethodField()

    def get_progress(self, obj) -> str:
        tasks = list(obj.tasks.all())
        return f"{sum(t.status == 'done' for t in tasks)}/{len(tasks)}"

    cost = s.SerializerMethodField()
    manager = s.CharField(source="manager.username")

    def get_cost(self, obj) -> str:
        expenses = sum(
            e.amount for e in obj.expense_set.all() if e.status in ("approved", "paid")
        )
        labour = sum(
            money(entry.rate * entry.minutes / Decimal(60))
            for task in obj.tasks.all()
            for entry in task.timeentry_set.all()
            if entry.approved
        )
        return str(money(expenses + labour))

    def to_representation(self, obj):
        row = super().to_representation(obj)
        if self.context["request"].user.pk != obj.manager_id:
            row.pop("budget")
            row.pop("cost")
        return row

    class Meta:
        model = Project
        fields = (
            "id",
            "name",
            "manager",
            "budget",
            "cost",
            "due",
            "client",
            "progress",
        )


class ProjectView(TeamView):
    queryset = Project.objects.prefetch_related(
        "expense_set", "tasks__timeentry_set"
    ).select_related("manager")
    serializer_class = ProjectSerializer
    search_fields = ("name",)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset.none()
        return super().get_queryset().filter(members=self.request.user)

    def roles_for_action(self):
        if self.action in ("create", "export"):
            return ("manager",)
        return super().roles_for_action()

    @command(ProjectInput, True)
    def create(self, request, company_id):
        return self.run(
            ProjectInput,
            lambda **data: ops.create_project(company_id, request.user, **data),
        )

    @extend_schema(responses={(200, "text/csv"): OpenApiTypes.STR})
    @action(detail=False, methods=["get"])
    def export(self, request, company_id):
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="projects.csv"'
        response["Cache-Control"] = "private, no-store"
        writer = csv.writer(response)
        writer.writerow(["Project", "Budget INR", "Approved costs INR"])
        for project in self.filter_queryset(
            self.get_queryset().filter(manager=request.user)
        ):
            row = self.get_serializer(project).data
            name = project.name
            if name.lstrip().startswith(("=", "+", "-", "@")):
                name = "'" + name
            writer.writerow([name, row["budget"], row["cost"]])
        return response


class Comment(s.Serializer):
    text = s.CharField(max_length=500)


class MilestoneForm(s.Serializer):
    project = s.IntegerField(min_value=1)
    name = s.CharField(max_length=100)
    due = s.DateField()


class MilestoneRow(s.ModelSerializer):
    progress = s.SerializerMethodField()

    def get_progress(self, obj) -> str:
        rows = list(obj.tasks.all())
        return f"{sum(t.status == 'done' for t in rows)}/{len(rows)}"

    class Meta:
        model = Milestone
        fields = ("id", "project", "name", "due", "progress")


class Milestones(TeamView):
    queryset = Milestone.objects.prefetch_related("tasks")
    serializer_class = MilestoneRow
    search_fields = ("name", "project__name")

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset.none()
        return super().get_queryset().filter(project__members=self.request.user)

    @command(MilestoneForm, True)
    def create(self, request, company_id):
        def apply(project, due, name):
            parent = get_object_or_404(
                ops.projects(company_id, request.user), pk=project, manager=request.user
            )
            if parent.due and due > parent.due:
                raise s.ValidationError("Milestone exceeds project deadline.")
            return Milestone.objects.create(
                company_id=company_id, project=parent, due=due, name=name
            )

        return self.run(MilestoneForm, apply)


class TaskInput(s.Serializer):
    target = s.IntegerField(required=False, min_value=1)
    priority = s.ChoiceField(
        choices=["low", "normal", "high", "urgent"], default="normal"
    )
    milestone = s.CharField(required=False, max_length=100)
    parent = s.IntegerField(required=False, min_value=1)
    project = s.IntegerField(min_value=1)
    title = s.CharField(max_length=180)
    assignee = s.CharField(max_length=150)
    due = s.DateField()
    depends_on = s.IntegerField(min_value=1, required=False)


class TaskSerializer(s.ModelSerializer):
    assignee = s.CharField(source="assignee.username")

    class Meta:
        model = Task
        fields = (
            "id",
            "title",
            "project",
            "assignee",
            "due",
            "depends_on",
            "status",
            "priority",
            "milestone",
            "parent",
            "comments",
        )


class TaskView(TeamView):
    queryset = Task.objects.select_related("assignee")
    serializer_class = TaskSerializer
    search_fields = ("title", "project__name")

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset.none()
        return super().get_queryset().filter(project__members=self.request.user)

    @command(Comment)
    @action(detail=True, methods=["post"])
    def comment(self, request, company_id, pk):
        return self.run(
            Comment, lambda text: ops.comment(company_id, request.user, pk, text)
        )

    @command(TaskInput, True)
    def create(self, request, company_id):
        return self.run(
            TaskInput, lambda **data: ops.create_task(company_id, request.user, **data)
        )

    @command()
    @action(detail=True, methods=["post"])
    def complete(self, request, company_id, pk):
        return self.run(None, lambda: ops.complete(company_id, request.user, pk))


class TimeInput(s.Serializer):
    task = s.IntegerField(min_value=1)
    minutes = s.IntegerField(min_value=1, max_value=1440)


class Rate(s.Serializer):
    rate = s.DecimalField(max_digits=14, decimal_places=2, min_value=0)


class TimeSerializer(s.ModelSerializer):
    user = s.CharField(source="user.username")

    class Meta:
        model = TimeEntry
        fields = ("id", "task", "user", "minutes", "approved")


class TimeView(TeamView):
    queryset = TimeEntry.objects.select_related("user")
    serializer_class = TimeSerializer
    search_fields = ("task__title", "user__username")

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset.none()
        return (
            super()
            .get_queryset()
            .filter(
                Q(user=self.request.user) | Q(task__project__manager=self.request.user)
            )
        )

    @command(TimeInput, True)
    def create(self, request, company_id):
        return self.run(
            TimeInput, lambda **data: ops.log_time(company_id, request.user, **data)
        )

    @command(Rate)
    @action(detail=True, methods=["post"])
    def approve(self, request, company_id, pk):
        return self.run(
            Rate, lambda rate: ops.approve_time(company_id, request.user, pk, rate)
        )


class MessageInput(s.Serializer):
    ticket = s.IntegerField(min_value=1)
    text = s.CharField(max_length=4000)
    internal = s.BooleanField(default=False)


class MessageRow(s.ModelSerializer):
    author = s.CharField(source="author.username")
    subject = s.CharField(source="ticket.subject")

    class Meta:
        model = TicketMessage
        fields = ("id", "subject", "ticket", "text", "internal", "author", "created_at")


class Messages(TeamView):
    queryset = TicketMessage.objects.select_related("ticket", "author")
    serializer_class = MessageRow
    search_fields = ("ticket__subject", "text")

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset.none()
        return (
            super()
            .get_queryset()
            .filter(
                Q(ticket__assigned_to=self.request.user)
                | Q(ticket__opened_by=self.request.user, internal=False)
            )
        )

    @command(MessageInput, True)
    def create(self, request, company_id):
        def apply(ticket, text, internal):
            parent = get_object_or_404(ops.tickets(company_id, request.user), pk=ticket)
            if internal and parent.assigned_to_id != request.user.pk:
                from rest_framework.exceptions import PermissionDenied

                raise PermissionDenied("Only the assignee can add private notes.")
            if not internal:
                recipient = (
                    parent.opened_by
                    if parent.assigned_to_id == request.user.pk
                    else parent.assigned_to
                )
                if recipient:
                    ops.notify(company_id, recipient, f"Reply: {parent.subject}")
            return TicketMessage.objects.create(
                company_id=company_id,
                ticket=parent,
                author=request.user,
                text=text,
                internal=internal,
            )

        return self.run(MessageInput, apply)


class TicketInput(s.Serializer):
    priority = s.ChoiceField(
        choices=["low", "normal", "high", "urgent"], default="normal"
    )
    due = s.DateField(required=False)
    subject = s.CharField(max_length=180)
    description = s.CharField(max_length=4000)
    assigned_to = s.CharField(max_length=150)


class Resolution(s.Serializer):
    resolution = s.CharField(max_length=4000)


class TicketSerializer(s.ModelSerializer):
    assigned_to = s.CharField(source="assigned_to.username")
    opened_by = s.CharField(source="opened_by.username")

    class Meta:
        model = Ticket
        fields = (
            "id",
            "subject",
            "description",
            "assigned_to",
            "opened_by",
            "status",
            "resolution",
            "priority",
            "due",
        )


class TicketView(TeamView):
    queryset = Ticket.objects.select_related("assigned_to", "opened_by")
    serializer_class = TicketSerializer
    search_fields = ("subject", "description")

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset.none()
        return (
            super()
            .get_queryset()
            .filter(Q(opened_by=self.request.user) | Q(assigned_to=self.request.user))
        )

    @command(TicketInput, True)
    def create(self, request, company_id):
        return self.run(
            TicketInput,
            lambda **data: ops.open_ticket(company_id, request.user, **data),
        )

    @command(Resolution)
    @action(detail=True, methods=["post"])
    def resolve(self, request, company_id, pk):
        return self.run(
            Resolution,
            lambda resolution: ops.change_ticket(
                company_id, request.user, pk, resolution
            ),
        )

    @command()
    @action(detail=True, methods=["post"])
    def reopen(self, request, company_id, pk):
        return self.run(None, lambda: ops.change_ticket(company_id, request.user, pk))


class Upload(s.Serializer):
    folder = s.CharField(max_length=120, default="General")
    previous = s.IntegerField(required=False, min_value=1)
    project = s.IntegerField(min_value=1, required=False)
    ticket = s.IntegerField(min_value=1, required=False)
    name = s.RegexField(r"^[\w .-]+\.(?:pdf|txt|png)$", max_length=150)
    content = s.CharField(max_length=1400000)

    def validate(self, attrs):
        if sum(key in attrs for key in ("project", "ticket", "previous")) != 1:
            raise s.ValidationError("Select exactly one parent.")
        try:
            data = base64.b64decode(attrs["content"], validate=True)
            ext = attrs["name"].split(".")[-1]
            if ext == "txt":
                data.decode("utf8")
            elif not data.startswith(
                {"pdf": b"%PDF-", "png": b"\x89PNG\r\n\x1a\n"}[ext]
            ):
                raise ValueError
            if not data or len(data) > 1048576:
                raise ValueError
        except (ValueError, binascii.Error) as exc:
            raise s.ValidationError(
                "Expected a matching PDF, PNG or UTF-8 text file up to 1 MiB."
            ) from exc
        attrs["content"] = data
        return attrs


class AttachmentSerializer(s.ModelSerializer):
    class Meta:
        model = Attachment
        fields = (
            "id",
            "name",
            "project",
            "ticket",
            "uploaded_at",
            "folder",
            "previous",
            "version",
        )


class AttachmentView(TeamView):
    queryset = Attachment.objects.defer("content")
    serializer_class = AttachmentSerializer
    search_fields = ("name", "folder")

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset.none()
        user = self.request.user
        company = self.kwargs["company_id"]
        return (
            super()
            .get_queryset()
            .filter(
                Q(project__in=ops.projects(company, user))
                | Q(ticket__in=ops.tickets(company, user))
            )
        )

    @command(Upload, True)
    def create(self, request, company_id):
        def apply(name, content, folder, project=None, ticket=None, previous=None):
            version = 1
            if previous:
                prior = get_object_or_404(
                    self.get_queryset().select_for_update(),
                    pk=previous,
                    uploader=request.user,
                )
                project, ticket = prior.project_id, prior.ticket_id
                version = prior.version + 1
                folder = prior.folder
            if project:
                get_object_or_404(ops.projects(company_id, request.user), pk=project)
            else:
                get_object_or_404(ops.tickets(company_id, request.user), pk=ticket)
            return Attachment.objects.create(
                company_id=company_id,
                project_id=project,
                ticket_id=ticket,
                name=name,
                content=content,
                folder=folder,
                uploader=request.user,
                previous_id=previous,
                version=version,
            )

        return self.run(Upload, apply)

    @extend_schema(responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["get"])
    def preview(self, request, **kwargs):
        from io import BytesIO

        from pypdf import PdfReader
        from rest_framework.response import Response

        row = self.get_object()
        if not row.name.endswith(".pdf"):
            raise s.ValidationError("Choose a PDF.")
        try:
            text = PdfReader(BytesIO(bytes(row.content))).pages[0].extract_text()[:8000]
        except Exception as exc:
            raise s.ValidationError("No readable preview.") from exc
        return Response(
            {"text": text or "No selectable text on page one."},
            headers={"Cache-Control": "private, no-store"},
        )

    @extend_schema(responses={(200, "application/octet-stream"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"])
    def download(self, request, **kwargs):
        row = self.get_object()
        response = HttpResponse(
            bytes(row.content), content_type="application/octet-stream"
        )
        from django.utils.http import content_disposition_header

        response["Content-Disposition"] = content_disposition_header(True, row.name)
        response["Cache-Control"] = "private, no-store"
        return response


class ReminderInput(s.Serializer):
    tasks = s.BooleanField()
    tickets = s.BooleanField()
    leads = s.BooleanField()


class PreferenceRow(s.ModelSerializer):
    class Meta:
        model = ReminderPreference
        fields = ("id", "tasks", "tickets", "leads")


class Preferences(TeamView):
    queryset = ReminderPreference.objects.all()
    serializer_class = PreferenceRow

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset.none()
        return super().get_queryset().filter(recipient=self.request.user)

    @command(ReminderInput, True)
    def create(self, request, company_id):
        return self.run(
            ReminderInput,
            lambda **data: ReminderPreference.objects.update_or_create(
                company_id=company_id, recipient=request.user, defaults=data
            )[0],
        )


class NotificationSerializer(s.ModelSerializer):
    class Meta:
        model = Notification
        fields = ("id", "message", "created_at", "read")


class NotificationView(TeamView):
    queryset = Notification.objects.all()
    serializer_class = NotificationSerializer
    search_fields = ("message",)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset.none()
        return super().get_queryset().filter(recipient=self.request.user)

    @command()
    @action(detail=True, methods=["post"])
    def read(self, request, **kwargs):
        def apply():
            item = self.get_object()
            item.read = True
            item.save(update_fields=["read"])
            return item

        return self.run(None, apply)
