from django.db import models

from apps.catalog.models import Variant
from apps.common.models import Master, Owned
from apps.organizations.models import Branch

from .lots import Lot, Pick, StockCount, StockReturn, Transfer

__all__ = (
    "Lot",
    "Pick",
    "StockBalance",
    "StockCount",
    "StockMovement",
    "StockReturn",
    "Transfer",
    "Warehouse",
)


class Warehouse(Master):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT)


class StockBalance(Owned):
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT)
    variant = models.ForeignKey(Variant, on_delete=models.PROTECT)
    on_hand = models.DecimalField(max_digits=18, decimal_places=3, default=0)
    reserved = models.DecimalField(max_digits=18, decimal_places=3, default=0)
    average_cost = models.DecimalField(max_digits=20, decimal_places=6, default=0)

    @property
    def available(self):
        return max(0, self.on_hand - self.reserved - self.unavailable)

    @property
    def unavailable(self):
        from apps.finance.services import today

        date = today()
        return sum(
            lot.quantity if lot.expires and lot.expires < date else lot.held
            for lot in self.lots.all()
        )

    class Meta:
        unique_together = (("warehouse", "variant"),)
        constraints = (
            models.CheckConstraint(
                condition=models.Q(reserved__gte=0, on_hand__gte=models.F("reserved")),
                name="valid_stock",
            ),
        )


def single_source():
    fields = (
        "receipt_line",
        "shipment_line",
        "transfer",
        "returned",
        "count",
        "supplier_return",
    )
    condition = models.Q()
    for source in fields:
        condition |= models.Q(
            **{field + "__isnull": field != source for field in fields}
        )
    return condition


class StockMovement(Owned):
    balance = models.ForeignKey(StockBalance, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=18, decimal_places=3)
    unit_cost = models.DecimalField(max_digits=20, decimal_places=6)
    receipt_line = models.OneToOneField(
        "purchasing.ReceiptLine", null=True, on_delete=models.PROTECT
    )
    shipment_line = models.OneToOneField(
        "sales.ShipmentLine", null=True, on_delete=models.PROTECT
    )
    transfer = models.ForeignKey(Transfer, null=True, on_delete=models.PROTECT)
    returned = models.OneToOneField(StockReturn, null=True, on_delete=models.PROTECT)
    supplier_return = models.OneToOneField(
        "finance.DebitNote", null=True, on_delete=models.PROTECT
    )
    count = models.OneToOneField(StockCount, null=True, on_delete=models.PROTECT)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["transfer", "balance"], name="one_transfer_leg"
            ),
            models.CheckConstraint(
                condition=single_source(), name="one_movement_source"
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        quantity__gt=0,
                        receipt_line__isnull=False,
                        shipment_line__isnull=True,
                    )
                    | models.Q(
                        quantity__lt=0,
                        receipt_line__isnull=True,
                        shipment_line__isnull=False,
                    )
                )
                | models.Q(transfer__isnull=False)
                | models.Q(returned__isnull=False, quantity__gt=0)
                | models.Q(count__isnull=False)
                | models.Q(supplier_return__isnull=False, quantity__lt=0),
                name="movement_source_matches_sign",
            ),
        )
