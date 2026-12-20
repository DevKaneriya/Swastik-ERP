from django.db import models

from apps.common.models import Owned


class Project(Owned):
    client = models.ForeignKey("partners.Customer", null=True, on_delete=models.PROTECT)
    due = models.DateField(null=True)
    name = models.CharField(max_length=150)
    budget = models.DecimalField(max_digits=18, decimal_places=2)
    manager = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    members = models.ManyToManyField("accounts.User", related_name="projects")

    class Meta:
        unique_together = (("company", "name"),)


class Milestone(Owned):
    project = models.ForeignKey(Project, on_delete=models.PROTECT)
    name = models.CharField(max_length=100)
    due = models.DateField()

    class Meta:
        unique_together = (("project", "name"),)


class Task(Owned):
    target = models.ForeignKey(
        Milestone, null=True, on_delete=models.PROTECT, related_name="tasks"
    )
    priority = models.CharField(max_length=15, default="normal")
    milestone = models.CharField(max_length=100, blank=True)
    parent = models.ForeignKey(
        "self", null=True, on_delete=models.PROTECT, related_name="children"
    )
    comments = models.TextField(blank=True)
    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name="tasks")
    title = models.CharField(max_length=180)
    assignee = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    due = models.DateField()
    status = models.CharField(max_length=20, default="open")
    depends_on = models.ForeignKey("self", null=True, on_delete=models.PROTECT)


class TimeEntry(Owned):
    task = models.ForeignKey(Task, on_delete=models.PROTECT)
    user = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    minutes = models.PositiveIntegerField()
    rate = models.DecimalField(max_digits=14, decimal_places=2)
    approved = models.BooleanField(default=False)


class TicketMessage(Owned):
    ticket = models.ForeignKey("Ticket", on_delete=models.PROTECT)
    author = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    text = models.CharField(max_length=4000)
    internal = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)


class Ticket(Owned):
    priority = models.CharField(max_length=15, default="normal")
    due = models.DateField(null=True)
    subject = models.CharField(max_length=180)
    description = models.TextField()
    opened_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="+"
    )
    assigned_to = models.ForeignKey(
        "accounts.User", null=True, on_delete=models.PROTECT, related_name="+"
    )
    status = models.CharField(max_length=20, default="open")
    resolution = models.TextField(blank=True)


class Attachment(Owned):
    folder = models.CharField(max_length=120, default="General")
    previous = models.OneToOneField("self", on_delete=models.PROTECT, null=True)
    version = models.PositiveIntegerField(default=1)
    project = models.ForeignKey(Project, on_delete=models.PROTECT, null=True)
    ticket = models.ForeignKey(Ticket, on_delete=models.PROTECT, null=True)
    name = models.CharField(max_length=150)
    content = models.BinaryField()
    uploader = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(project__isnull=True, ticket__isnull=False)
                | models.Q(project__isnull=False, ticket__isnull=True),
                name="private_file_parent",
            ),
        )


class ReminderPreference(Owned):
    recipient = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    tasks = models.BooleanField(default=True)
    tickets = models.BooleanField(default=True)
    leads = models.BooleanField(default=True)

    class Meta:
        unique_together = (("company", "recipient"),)


class Notification(Owned):
    event = models.CharField(max_length=100, null=True)

    class Meta:
        unique_together = (("company", "recipient", "event"),)

    recipient = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    message = models.CharField(max_length=220)
    created_at = models.DateTimeField(auto_now_add=True)
    read = models.BooleanField(default=False)
