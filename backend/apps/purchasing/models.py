from django.conf import settings
from django.db import models

from apps.catalog.models import Variant
from apps.common.models import Owned
from apps.inventory.models import Warehouse
from apps.partners.models import Supplier


class PurchaseOrder(Owned):
    number = models.CharField(max_length=40)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT)
    address = models.CharField(max_length=300)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT)
    status = models.CharField(max_length=30, default="draft")
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    promised_date = models.DateField(null=True)
    reason = models.CharField(max_length=300, blank=True)

    class Meta:
        unique_together = (("company", "number"),)


class PurchaseOrderLine(Owned):
    order = models.ForeignKey(
        PurchaseOrder, on_delete=models.PROTECT, related_name="lines"
    )
    variant = models.ForeignKey(Variant, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=18, decimal_places=3)
    unit_price = models.DecimalField(max_digits=18, decimal_places=2)
    received = models.DecimalField(max_digits=18, decimal_places=3, default=0)

    class Meta:
        unique_together = (("order", "variant"),)
        constraints = (
            models.CheckConstraint(
                condition=models.Q(
                    quantity__gt=0,
                    unit_price__gte=0,
                    received__gte=0,
                    received__lte=models.F("quantity"),
                ),
                name="valid_received",
            ),
        )


class Receipt(Owned):
    order = models.ForeignKey(
        PurchaseOrder, on_delete=models.PROTECT, related_name="receipts"
    )
    number = models.CharField(max_length=40)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    posted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = (("company", "number"),)


class ReceiptLine(Owned):
    receipt = models.ForeignKey(Receipt, on_delete=models.PROTECT, related_name="lines")
    order_line = models.ForeignKey(PurchaseOrderLine, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=18, decimal_places=3)

    class Meta:
        unique_together = (("receipt", "order_line"),)


class QuoteRequest(Owned):
    variant = models.ForeignKey("catalog.Variant", on_delete=models.PROTECT)
    warehouse = models.ForeignKey("inventory.Warehouse", on_delete=models.PROTECT)
    quantity = models.PositiveBigIntegerField()
    deadline = models.DateField()
    order = models.OneToOneField(PurchaseOrder, null=True, on_delete=models.PROTECT)


class Offer(Owned):
    request = models.ForeignKey(
        QuoteRequest, on_delete=models.PROTECT, related_name="offers"
    )
    supplier = models.ForeignKey("partners.Supplier", on_delete=models.PROTECT)
    price = models.DecimalField(max_digits=14, decimal_places=2)
    lead_days = models.PositiveIntegerField()
    chosen = models.BooleanField(default=False)

    class Meta:
        unique_together = (("request", "supplier"),)
