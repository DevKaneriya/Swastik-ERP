from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.common.commands import require
from apps.organizations.models import Membership
from apps.partners.models import Customer

from .models import Milestone, Notification, Project, Task, Ticket, TimeEntry


def member(company: int, username: str):
    return get_object_or_404(
        Membership,
        company_id=company,
        user__username=username,
        user__is_active=True,
        active=True,
    ).user


def projects(company: int, user):
    return Project.objects.filter(company_id=company, members=user)


def tickets(company: int, user):
    return Ticket.objects.filter(
        Q(opened_by=user) | Q(assigned_to=user), company_id=company
    )


def notify(company: int, user, message: str):
    # In-app notifications live in the same transaction and only become visible on commit.
    Notification.objects.create(company_id=company, recipient=user, message=message)


def create_project(
    company: int, actor, name: str, budget, members: str = "", client=None, due=None
):
    if client:
        client = get_object_or_404(Customer, company_id=company, pk=client, active=True)
    project = Project.objects.create(
        company_id=company,
        name=name,
        budget=budget,
        manager=actor,
        client=client,
        due=due,
    )
    project.members.add(actor)
    for username in {item.strip() for item in members.split(",") if item.strip()}:
        user = member(company, username)
        project.members.add(user)
        notify(company, user, f"Added to {name}")
    return project


def create_task(
    company: int, actor, project: int, assignee: str, depends_on=None, **data
):
    parent = get_object_or_404(projects(company, actor), pk=project, manager=actor)
    user = member(company, assignee)
    require(
        parent.members.filter(pk=user.pk).exists(), "Assignee must be a project member."
    )
    # Dependencies are immutable and must already exist in the same project.
    target = data.pop("target", None)
    if target:
        milestone = get_object_or_404(
            Milestone, pk=target, company_id=company, project=parent
        )
        require(data["due"] <= milestone.due, "Task must finish by its milestone.")
        data.update(target=milestone, milestone=milestone.name)
    parent_id = data.pop("parent", None)
    if parent_id:
        group = get_object_or_404(
            Task.objects.select_for_update(),
            company_id=company,
            project=parent,
            pk=parent_id,
        )
        require(
            group.status == "open",
            "Choose an open parent.",
        )
    if depends_on:
        # Siblings can reference older siblings only; a child cannot block itself through its parent.
        get_object_or_404(
            Task, company_id=company, project=parent, pk=depends_on, parent_id=parent_id
        )
    task = Task.objects.create(
        company_id=company,
        project=parent,
        assignee=user,
        depends_on_id=depends_on,
        parent_id=parent_id,
        **data,
    )
    notify(company, user, f"Assigned: {task.title}")
    return task


def complete(company: int, actor, pk: int):
    task = get_object_or_404(
        Task.objects.select_for_update(),
        company_id=company,
        pk=pk,
        project__in=projects(company, actor),
    )
    require(
        actor.pk in (task.assignee_id, task.project.manager_id),
        "Only assigned staff or project manager can complete this task.",
    )
    require(
        task.status == "open"
        and (not task.depends_on_id or task.depends_on.status == "done"),
        "Complete dependencies first or check task status.",
    )
    require(
        not task.children.exclude(status="done").exists(),
        "Complete the subtasks first.",
    )
    task.status = "done"
    task.save()
    notify(company, task.project.manager, f"Completed: {task.title}")
    return task


def comment(company, actor, pk, text):
    task = get_object_or_404(
        Task.objects.select_for_update(),
        pk=pk,
        company_id=company,
        project__in=projects(company, actor),
    )
    task.comments += f"{timezone.localtime():%Y-%m-%d %H:%M} {actor.username}: {text}\n"
    task.save(update_fields=["comments"])
    return task


def log_time(company: int, actor, task: int, minutes: int):
    row = get_object_or_404(
        Task,
        company_id=company,
        pk=task,
        assignee=actor,
        project__in=projects(company, actor),
    )
    return TimeEntry.objects.create(
        company_id=company, task=row, user=actor, minutes=minutes, rate=0
    )


def approve_time(company: int, actor, pk: int, rate):
    row = get_object_or_404(
        TimeEntry.objects.select_for_update(),
        company_id=company,
        pk=pk,
        task__project__manager=actor,
    )
    require(
        not row.approved and row.user_id != actor.pk,
        "Cannot approve own or previously approved time.",
    )
    row.rate = rate
    row.approved = True
    row.save()
    return row


def open_ticket(company: int, actor, assigned_to: str, **data):
    user = member(company, assigned_to)
    ticket = Ticket.objects.create(
        company_id=company, opened_by=actor, assigned_to=user, **data
    )
    notify(company, user, f"Ticket assigned: {ticket.subject}")
    return ticket


def change_ticket(company: int, actor, pk: int, resolution=None):
    ticket = get_object_or_404(tickets(company, actor).select_for_update(), pk=pk)
    if resolution:
        require(
            ticket.status == "open" and ticket.assigned_to_id == actor.pk,
            "Only the assignee can resolve an open ticket.",
        )
        ticket.status = "resolved"
        ticket.resolution = resolution
        recipient = ticket.opened_by
    else:
        require(
            ticket.status == "resolved" and ticket.opened_by_id == actor.pk,
            "Only the requester can reopen this ticket.",
        )
        ticket.status = "open"
        recipient = ticket.assigned_to
    ticket.save()
    notify(company, recipient, f"Ticket {ticket.status}: {ticket.subject}")
    return ticket
