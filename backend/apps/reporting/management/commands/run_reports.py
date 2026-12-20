from datetime import timedelta
from types import SimpleNamespace

from django.core.management.base import BaseCommand
from django.db import transaction
from rest_framework.exceptions import PermissionDenied

from apps.finance.services import today
from apps.reporting.models import SavedReport
from apps.reporting.views import Filters, result
from apps.work.services import notify


class Command(BaseCommand):
    help = "Run due report checks once per interval; notify privately without retaining sensitive results."

    def handle(self, **options):
        day = today()
        due = SavedReport.objects.filter(
            next_run__lte=day, membership__active=True, membership__user__is_active=True
        )
        count = 0
        for pk in list(due.values_list("pk", flat=True)):
            with transaction.atomic():
                view = (
                    due.select_for_update()
                    .select_related("membership__user")
                    .filter(pk=pk)
                    .first()
                )
                if not view:
                    continue
                member = view.membership
                form = Filters(data=view.filters)
                form.is_valid(raise_exception=True)
                try:
                    result(
                        member, SimpleNamespace(user=member.user), form.validated_data
                    )
                except PermissionDenied:
                    view.frequency = "manual"
                    view.next_run = None
                else:
                    view.last_run = day
                    view.next_run = day + timedelta(
                        days=7 if view.frequency == "weekly" else 1
                    )
                    notify(
                        member.company_id,
                        member.user,
                        f"Scheduled report checked: {view.name}. Open Reports for current results.",
                    )
                    count += 1
                view.save()
        self.stdout.write(f"Completed {count} report checks.")
