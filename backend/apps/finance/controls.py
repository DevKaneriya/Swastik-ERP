from decimal import Decimal

from django.db.models import Sum
from django.shortcuts import get_object_or_404
from rest_framework import serializers as s
from rest_framework.decorators import action

from apps.common.commands import command, locked, require
from apps.common.services import next_number
from apps.partners.models import Customer

from .models import (
    Account,
    Allocation,
    Budget,
    Expense,
    Invoice,
    Journal,
    Payment,
    RecurringExpense,
)
from .services import journal, today
from .views import FinanceView, JournalSerializer, PaymentSerializer


class Amount(s.Serializer):
    amount = s.DecimalField(max_digits=18, decimal_places=2, min_value=Decimal("0.01"))


class Advance(Amount):
    customer = s.IntegerField(min_value=1)
    reference = s.CharField(max_length=100)


class Apply(Amount):
    invoice = s.IntegerField(min_value=1)


class AdvanceRow(PaymentSerializer):
    remaining = s.SerializerMethodField()

    def get_remaining(self, obj) -> str:
        return (
            "0.00"
            if obj.reversed
            else str(obj.amount - sum(a.amount for a in obj.allocations.all()))
        )

    class Meta(PaymentSerializer.Meta):
        fields = PaymentSerializer.Meta.fields + ("remaining",)


class Advances(FinanceView):
    queryset = Payment.objects.filter(customer__isnull=False).prefetch_related(
        "allocations__invoice"
    )
    serializer_class = AdvanceRow
    search_fields = ("number", "reference", "customer__name")

    @command(Advance, True)
    def create(self, request, company_id):
        def apply(customer, amount, reference):
            party = get_object_or_404(
                Customer, company_id=company_id, pk=customer, active=True
            )
            row = Payment.objects.create(
                company_id=company_id,
                actor=request.user,
                number=next_number(company_id, "ADV"),
                amount=amount,
                reference=reference,
                customer=party,
            )
            journal(
                company_id,
                request.user,
                row.number,
                "Bank",
                "Customer advances",
                amount,
            )
            return row

        return self.run(Advance, apply)

    @command(Apply)
    @action(detail=True, methods=["post"])
    def allocate(self, request, company_id, pk):
        def apply(invoice, amount):
            row = locked(Payment, company_id, pk)
            doc = locked(Invoice, company_id, invoice)
            require(
                row.customer_id
                and not row.reversed
                and doc.sale_id
                and doc.sale.customer_id == row.customer_id,
                "Choose an active advance for this customer.",
            )
            require(
                amount <= doc.outstanding
                and amount + sum(a.amount for a in row.allocations.all()) <= row.amount,
                "Amount exceeds available balance.",
            )
            item, created = Allocation.objects.get_or_create(
                company_id=company_id,
                invoice=doc,
                payment=row,
                defaults={"amount": amount},
            )
            if not created:
                item.amount += amount
                item.save(update_fields=["amount"])
            journal(
                company_id,
                request.user,
                f"{row.number} to {doc.number} {item.amount}",
                "Customer advances",
                "Receivables",
                amount,
            )
            return item

        return self.run(Apply, apply)


def spend(budget):
    return (
        Expense.objects.filter(
            company=budget.company,
            category__iexact=budget.category,
            period=budget.month,
            status__in=["approved", "paid"],
        ).aggregate(value=Sum("amount"))["value"]
        or 0
    )


def check_budget(expense):
    from apps.organizations.models import Company

    Company.objects.select_for_update().get(pk=expense.company_id)
    expense.period = expense.period or today().replace(day=1)
    budget = (
        Budget.objects.select_for_update()
        .filter(
            company=expense.company,
            month=expense.period,
            category__iexact=expense.category,
        )
        .first()
    )
    if budget:
        require(
            spend(budget) + expense.amount <= budget.amount,
            "Monthly category budget exceeded.",
        )


class Limit(Amount):
    month = s.DateField()
    category = s.CharField(max_length=80)


class LimitRow(s.ModelSerializer):
    spent = s.SerializerMethodField()

    def get_spent(self, obj) -> str:
        return str(spend(obj))

    class Meta:
        model = Budget
        fields = ("id", "month", "category", "amount", "spent")


class Budgets(FinanceView):
    queryset = Budget.objects.all()
    serializer_class = LimitRow
    search_fields = ("category",)

    @command(Limit, True)
    def create(self, request, company_id):
        def apply(month, category, amount):
            require(month.day == 1, "Choose a month start.")
            from apps.organizations.models import Company

            Company.objects.select_for_update().get(pk=company_id)
            row = Budget.objects.create(
                company_id=company_id,
                month=month,
                category=category.lower(),
                amount=amount,
            )
            require(spend(row) <= amount, "Already exceeds this limit.")
            return row

        return self.run(Limit, apply)


class Schedule(Limit):
    description = s.CharField(max_length=240)


class ScheduleRow(s.ModelSerializer):
    class Meta:
        model = RecurringExpense
        fields = ("id", "description", "category", "amount", "next_month", "active")


class Schedules(FinanceView):
    queryset = RecurringExpense.objects.all()
    serializer_class = ScheduleRow
    search_fields = ("description", "category")

    @command(Schedule, True)
    def create(self, request, company_id):
        def apply(month, **data):
            require(
                month.day == 1
                and month.year < 9999
                and month >= today().replace(day=1),
                "Start in the current or a future month.",
            )
            return RecurringExpense.objects.create(
                company_id=company_id, owner=request.user, next_month=month, **data
            )

        return self.run(Schedule, apply)

    @command()
    @action(detail=True, methods=["post"])
    def stop(self, request, company_id, pk):
        def apply():
            row = locked(RecurringExpense, company_id, pk)
            row.active = False
            row.save()
            return row

        return self.run(None, apply)


class AccountInput(s.Serializer):
    name = s.CharField(max_length=60)
    parent = s.IntegerField(required=False, min_value=1)
    kind = s.ChoiceField(choices=["asset", "liability", "equity", "income", "expense"])


class AccountRow(s.ModelSerializer):
    class Meta:
        model = Account
        fields = ("id", "name", "parent", "kind")


class Accounts(FinanceView):
    queryset = Account.objects.all()
    serializer_class = AccountRow
    search_fields = ("name", "kind")

    @command(AccountInput, True)
    def create(self, request, company_id):
        def apply(name, kind, parent=None):
            from apps.reporting.reports import ASSETS, EXPENSES, INCOME, LIABILITIES

            require(
                name.lower()
                not in {n.lower() for n in ASSETS | LIABILITIES | INCOME | EXPENSES}
                and not self.get_queryset().filter(name__iexact=name).exists(),
                "Account name already reserved.",
            )
            if parent:
                get_object_or_404(self.get_queryset(), pk=parent, kind=kind)
            return Account.objects.create(
                company_id=company_id, name=name, kind=kind, parent_id=parent
            )

        return self.run(AccountInput, apply)


class EntryInput(Amount):
    debit = s.IntegerField(min_value=1)
    credit = s.IntegerField(min_value=1)
    reason = s.CharField(max_length=300)


class Entries(FinanceView):
    queryset = Journal.objects.filter(source__startswith="MAN-")
    serializer_class = JournalSerializer
    search_fields = ("number", "debit", "credit", "reason")

    @command(EntryInput, True)
    def create(self, request, company_id):
        def apply(debit, credit, amount, reason):
            require(debit != credit, "Choose two accounts.")
            names = [
                get_object_or_404(Account, company_id=company_id, pk=pk).name
                for pk in (debit, credit)
            ]
            return journal(
                company_id,
                request.user,
                next_number(company_id, "MAN"),
                *names,
                amount,
                reason=reason,
            )

        return self.run(EntryInput, apply)

    @command()
    @action(detail=True, methods=["post"])
    def undo(self, request, company_id, pk):
        def apply():
            row = get_object_or_404(self.get_queryset().select_for_update(), pk=pk)
            require(
                not Journal.objects.filter(reversal_of=row).exists(),
                "Already reversed.",
            )
            return journal(
                company_id,
                request.user,
                "Reverse " + row.source,
                row.credit,
                row.debit,
                row.amount,
                reversal_of=row,
                reason="Manual reversal",
            )

        return self.run(None, apply)
