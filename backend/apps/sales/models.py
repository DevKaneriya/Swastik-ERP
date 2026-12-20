from django.conf import settings
from django.db import models

from apps.catalog.models import Variant
from apps.common.models import Owned
from apps.inventory.models import Warehouse
from apps.partners.models import Customer


class SalesOrder(Owned):
    number = models.CharField(max_length=40)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT)
    address = models.CharField(max_length=300)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT)
    status = models.CharField(max_length=30, default="draft")
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    confirmed_at = models.DateTimeField(null=True)
    reason = models.CharField(max_length=300, blank=True)

    class Meta:
        unique_together = (("company", "number"),)


class SalesOrderLine(Owned):
    order = models.ForeignKey(
        SalesOrder, on_delete=models.PROTECT, related_name="lines"
    )
    variant = models.ForeignKey(Variant, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=18, decimal_places=3)
    unit_price = models.DecimalField(max_digits=18, decimal_places=2)
    dispatched = models.DecimalField(max_digits=18, decimal_places=3, default=0)

    class Meta:
        unique_together = (("order", "variant"),)
        constraints = (
            models.CheckConstraint(
                condition=models.Q(
                    quantity__gt=0,
                    unit_price__gte=0,
                    dispatched__gte=0,
                    dispatched__lte=models.F("quantity"),
                ),
                name="valid_dispatched",
            ),
        )


class Shipment(Owned):
    carrier_reference = models.CharField(max_length=100, blank=True)
    proof = models.CharField(max_length=300, blank=True)
    failure = models.CharField(max_length=300, blank=True)
    order = models.ForeignKey(
        SalesOrder, on_delete=models.PROTECT, related_name="shipments"
    )
    number = models.CharField(max_length=40)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    posted_at = models.DateTimeField(auto_now_add=True)
    delivered_at = models.DateTimeField(null=True)

    class Meta:
        unique_together = (("company", "number"),)


class ShipmentLine(Owned):
    shipment = models.ForeignKey(
        Shipment, on_delete=models.PROTECT, related_name="lines"
    )
    order_line = models.ForeignKey(SalesOrderLine, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=18, decimal_places=3)

    class Meta:
        unique_together = (("shipment", "order_line"),)


class Reservation(Owned):
    line = models.OneToOneField(SalesOrderLine, on_delete=models.PROTECT)
    remaining = models.DecimalField(max_digits=18, decimal_places=3)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(remaining__gte=0), name="reservation_nonnegative"
            ),
        )
