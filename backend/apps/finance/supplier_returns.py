from django.db.models import Sum
from rest_framework import serializers as s

from apps.common.commands import command, locked, require
from apps.common.services import next_number
from apps.inventory.models import StockMovement
from apps.inventory.operations import locked_lot, remove

from .models import DebitNote, Invoice, InvoiceLine
from .services import journal, money, return_amounts
from .views import FinanceView


def return_goods(company, actor, lot, quantity, reason):
    stock, batch = locked_lot(company, lot)
    line = InvoiceLine.objects.filter(
        company_id=company, receipt_line=batch.origin, active=True
    ).first()
    require(line, "Bill the original receipt before issuing a debit note.")
    bill = locked(Invoice, company, line.invoice_id)
    require(not bill.reversed, "Bill reversed.")
    previous = (
        bill.debitnote_set.filter(lot__origin=batch.origin).aggregate(
            q=Sum("quantity")
        )["q"]
        or 0
    )
    net, tax = return_amounts(line, previous, quantity)
    cost = stock.average_cost
    remove(stock, batch, quantity)
    note = DebitNote.objects.create(
        company_id=company,
        actor=actor,
        number=next_number(company, "DN"),
        invoice=bill,
        lot=batch,
        quantity=quantity,
        reason=reason,
        amount=net + tax,
    )
    StockMovement.objects.create(
        company_id=company,
        balance=stock,
        quantity=-quantity,
        unit_cost=cost,
        supplier_return=note,
    )
    bill.debited += note.amount
    bill.save(update_fields=["debited"])
    value = money(quantity * cost)
    journal(company, actor, note.number, "Payables", "Inventory", value, reason=reason)
    if tax:
        journal(company, actor, note.number + " tax", "Payables", "Input tax", tax)
    if value != net:
        accounts = (
            ("Payables", "Purchase variance")
            if net > value
            else ("Purchase variance", "Payables")
        )
        journal(company, actor, note.number + " variance", *accounts, abs(value - net))
    return note


class SupplierReturnInput(s.Serializer):
    lot = s.IntegerField(min_value=1)
    quantity = s.IntegerField(min_value=1, max_value=10**12)
    reason = s.CharField(max_length=300)


class Note(s.ModelSerializer):
    bill = s.CharField(source="invoice.number")

    class Meta:
        model = DebitNote
        fields = ("id", "number", "bill", "lot", "quantity", "amount", "reason")


class SupplierReturns(FinanceView):
    queryset = DebitNote.objects.select_related("invoice")
    serializer_class = Note
    search_fields = ("number", "invoice__number", "reason")

    @command(SupplierReturnInput, True)
    def create(self, request, company_id):
        return self.run(
            SupplierReturnInput,
            lambda **data: return_goods(company_id, request.user, **data),
        )
