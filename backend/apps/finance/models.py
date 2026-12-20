from django.conf import settings
from django.db import models

from apps.common.models import Owned


class Document(Owned):
    number = models.CharField(max_length=40)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True
        unique_together = (("company", "number"),)


class Invoice(Document):
    issuer_address = models.CharField(max_length=300, blank=True)
    registration = models.CharField(max_length=80, blank=True)
    footer = models.CharField(max_length=240, blank=True)
    discount_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    tax_label = models.CharField(max_length=40, default="Tax")
    discount = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    tax = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    debited = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    supplier_reference = models.CharField(max_length=100, blank=True, default="")
    reference_supplier = models.ForeignKey(
        "partners.Supplier", null=True, on_delete=models.PROTECT
    )
    issuer = models.CharField(max_length=150, default="")
    sale = models.ForeignKey("sales.SalesOrder", null=True, on_delete=models.PROTECT)
    purchase = models.ForeignKey(
        "purchasing.PurchaseOrder", null=True, on_delete=models.PROTECT
    )
    party = models.CharField(max_length=150)
    address = models.CharField(max_length=300)
    total = models.DecimalField(max_digits=18, decimal_places=2)
    due_date = models.DateField()
    reversed = models.BooleanField(default=False)

    @property
    def outstanding(self):
        if self.reversed:
            return 0
        return (
            self.total
            - self.debited
            - sum(
                (-a.amount if a.payment.is_refund else a.amount)
                for a in self.allocations.all()
                if not a.payment.reversed
            )
            - sum(c.amount for c in self.credits.all())
        )

    class Meta(Document.Meta):
        constraints = (
            models.UniqueConstraint(
                fields=["reference_supplier", "supplier_reference"],
                condition=models.Q(reversed=False, reference_supplier__isnull=False),
                name="unique_active_supplier_reference",
            ),
            models.CheckConstraint(
                condition=models.Q(sale__isnull=True, purchase__isnull=False)
                | models.Q(sale__isnull=False, purchase__isnull=True),
                name="one_invoice_source",
            ),
        )


class InvoiceLine(Owned):
    discount = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    tax = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="lines")
    shipment_line = models.ForeignKey(
        "sales.ShipmentLine", on_delete=models.PROTECT, null=True
    )
    receipt_line = models.ForeignKey(
        "purchasing.ReceiptLine", on_delete=models.PROTECT, null=True
    )
    sku = models.CharField(max_length=80)
    quantity = models.DecimalField(max_digits=18, decimal_places=3)
    unit_price = models.DecimalField(max_digits=18, decimal_places=2)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["shipment_line"],
                condition=models.Q(active=True),
                name="bill_shipment_once",
            ),
            models.UniqueConstraint(
                fields=["receipt_line"],
                condition=models.Q(active=True),
                name="bill_receipt_once",
            ),
        )


class Payment(Document):
    customer = models.ForeignKey(
        "partners.Customer", null=True, on_delete=models.PROTECT
    )
    bank_reference = models.CharField(max_length=120, null=True)
    cleared_on = models.DateField(null=True)

    class Meta(Document.Meta):
        unique_together = (("company", "number"), ("company", "bank_reference"))

    is_refund = models.BooleanField(default=False)
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    outgoing = models.BooleanField(default=False)
    reference = models.CharField(max_length=100)
    reversed = models.BooleanField(default=False)


class Allocation(Owned):
    payment = models.ForeignKey(
        Payment, on_delete=models.PROTECT, related_name="allocations"
    )
    invoice = models.ForeignKey(
        Invoice, on_delete=models.PROTECT, related_name="allocations"
    )
    amount = models.DecimalField(max_digits=18, decimal_places=2)

    class Meta:
        unique_together = (("payment", "invoice"),)
        constraints = (
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="positive_allocation"
            ),
        )


class CreditNote(Document):
    invoice = models.ForeignKey(
        Invoice, on_delete=models.PROTECT, related_name="credits"
    )
    returned = models.OneToOneField("inventory.StockReturn", on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=18, decimal_places=2)


class Journal(Document):
    # One equal debit/credit pair per source event; unequal sides cannot be stored.
    source = models.CharField(max_length=100)
    debit = models.CharField(max_length=60)
    credit = models.CharField(max_length=60)
    amount = models.DecimalField(max_digits=24, decimal_places=2)
    posting_date = models.DateField()
    reversal_of = models.OneToOneField("self", null=True, on_delete=models.PROTECT)
    reason = models.CharField(max_length=300, blank=True)

    class Meta(Document.Meta):
        unique_together = (("company", "number"), ("company", "source"))
        constraints = (
            models.CheckConstraint(
                condition=models.Q(amount__gte=0) & ~models.Q(debit=models.F("credit")),
                name="balanced_pair",
            ),
        )


class PeriodLock(Owned):
    through = models.DateField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)


class Expense(Document):
    category = models.CharField(max_length=80, default="General")
    template = models.ForeignKey(
        "RecurringExpense", null=True, on_delete=models.PROTECT
    )
    period = models.DateField(null=True)

    class Meta(Document.Meta):
        unique_together = (("company", "number"), ("template", "period"))

    description = models.CharField(max_length=240)
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    project = models.ForeignKey("work.Project", on_delete=models.PROTECT, null=True)
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )
    status = models.CharField(max_length=16, default="submitted")


class Lead(Owned):
    source = models.CharField(max_length=100, blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT
    )
    stage = models.CharField(max_length=20, default="new")
    follow_up = models.DateField(null=True)
    notes = models.TextField(blank=True)
    name = models.CharField(max_length=150)
    address = models.CharField(max_length=300, blank=True)
    customer = models.ForeignKey(
        "partners.Customer", null=True, on_delete=models.PROTECT
    )


class Quote(Document):
    customer = models.ForeignKey("partners.Customer", on_delete=models.PROTECT)
    warehouse = models.ForeignKey("inventory.Warehouse", on_delete=models.PROTECT)
    expires = models.DateField()
    approved = models.BooleanField(default=False)
    order = models.OneToOneField(
        "sales.SalesOrder", null=True, on_delete=models.PROTECT
    )


class QuoteLine(Owned):
    quote = models.ForeignKey(Quote, on_delete=models.PROTECT, related_name="lines")
    variant = models.ForeignKey("catalog.Variant", on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=18, decimal_places=3)
    unit_price = models.DecimalField(max_digits=18, decimal_places=2)


class DebitNote(Document):
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT)
    lot = models.ForeignKey("inventory.Lot", on_delete=models.PROTECT)
    quantity = models.PositiveBigIntegerField()
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    reason = models.CharField(max_length=300)


class RecurringExpense(Owned):
    owner = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    description = models.CharField(max_length=240)
    category = models.CharField(max_length=80)
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    next_month = models.DateField()
    active = models.BooleanField(default=True)


class Budget(Owned):
    category = models.CharField(max_length=80)
    month = models.DateField()
    amount = models.DecimalField(max_digits=18, decimal_places=2)

    class Meta:
        unique_together = (("company", "month", "category"),)


class Account(Owned):
    name = models.CharField(max_length=60)
    parent = models.ForeignKey("self", null=True, on_delete=models.PROTECT)
    kind = models.CharField(max_length=20)

    class Meta:
        unique_together = (("company", "name"),)
