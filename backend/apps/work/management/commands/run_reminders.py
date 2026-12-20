from django.core.management.base import BaseCommand

from apps.finance.models import Lead
from apps.finance.services import today
from apps.organizations.models import Membership
from apps.work.models import Notification, ReminderPreference, Task, Ticket


class Command(BaseCommand):
    help = "Post one private daily summary of due work. Safe to retry."

    def handle(self, **options):
        day = today()
        count = 0
        for member in Membership.objects.filter(
            active=True, user__is_active=True
        ).iterator():
            company = member.company_id
            user = member.user_id
            pref = ReminderPreference.objects.filter(
                company_id=company, recipient_id=user
            ).first()
            totals = {}
            if not pref or pref.tasks:
                totals["tasks"] = Task.objects.filter(
                    company_id=company,
                    assignee_id=user,
                    project__members=user,
                    due__lte=day,
                    status="open",
                ).count()
            if not pref or pref.tickets:
                totals["tickets"] = Ticket.objects.filter(
                    company_id=company, assigned_to_id=user, due__lte=day, status="open"
                ).count()
            if member.role in ("owner", "sales") and (not pref or pref.leads):
                totals["follow-ups"] = Lead.objects.filter(
                    company_id=company,
                    owner_id=user,
                    follow_up__lte=day,
                    stage__in=["new", "opportunity"],
                ).count()
            if any(totals.values()):
                message = (
                    "Due by "
                    + str(day)
                    + ": "
                    + ", ".join(f"{n} {k}" for k, n in totals.items() if n)
                )
                _, created = Notification.objects.get_or_create(
                    company_id=company,
                    recipient_id=user,
                    event=f"due:{day}",
                    defaults={"message": message},
                )
                count += int(created)
        self.stdout.write(f"{count} summaries posted.")
