from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.common.models import AuditEvent
from apps.common.services import next_number
from apps.finance.models import Expense, RecurringExpense
from apps.finance.services import today
from apps.organizations.models import Membership


class Command(BaseCommand):
    help = "Generate due monthly claims for independent review; never approve or pay."

    def handle(self, **options):
        count = 0
        for pk in RecurringExpense.objects.filter(
            active=True, next_month__lte=today()
        ).values_list("pk", flat=True):
            with transaction.atomic():
                row = RecurringExpense.objects.select_for_update().get(pk=pk)
                if (
                    not row.active
                    or not Membership.objects.filter(
                        company=row.company,
                        user=row.owner,
                        user__is_active=True,
                        active=True,
                        role__in=["owner", "accountant"],
                    ).exists()
                ):
                    continue
                while row.next_month <= today():
                    claim = Expense.objects.create(
                        company=row.company,
                        actor=row.owner,
                        template=row,
                        period=row.next_month,
                        number=next_number(row.company_id, "EXP"),
                        category=row.category,
                        description=row.description,
                        amount=row.amount,
                    )
                    AuditEvent.objects.create(
                        company=row.company,
                        actor=row.owner,
                        action="expenses.schedule",
                        record=claim.number,
                    )
                    row.next_month = (row.next_month + timedelta(days=32)).replace(
                        day=1
                    )
                    count += 1
                row.save()
        self.stdout.write(f"{count} claims submitted.")
