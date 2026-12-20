from django.db import models

from apps.common.models import Owned


class Lot(Owned):
    balance = models.ForeignKey(
        "inventory.StockBalance", on_delete=models.PROTECT, related_name="lots"
    )
    origin = models.ForeignKey("purchasing.ReceiptLine", on_delete=models.PROTECT)
    batch = models.CharField(max_length=80)
    expires = models.DateField(null=True)
    quantity = models.PositiveBigIntegerField()
    held = models.PositiveBigIntegerField(default=0)

    class Meta:
        unique_together = (("balance", "origin"),)
        constraints = (
            models.CheckConstraint(
                condition=models.Q(held__lte=models.F("quantity")),
                name="hold_within_lot",
            ),
        )


class Pick(Owned):
    lot = models.ForeignKey(Lot, on_delete=models.PROTECT, related_name="picks")
    shipment_line = models.ForeignKey(
        "sales.ShipmentLine", on_delete=models.PROTECT, related_name="picks"
    )
    quantity = models.PositiveBigIntegerField()
    returned = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(returned__lte=models.F("quantity")),
                name="return_within_pick",
            ),
        )


class StockReturn(Owned):
    number = models.CharField(max_length=40)
    pick = models.ForeignKey(Pick, on_delete=models.PROTECT)
    quantity = models.PositiveBigIntegerField()
    quarantine = models.PositiveBigIntegerField()
    reason = models.CharField(max_length=300)
    actor = models.ForeignKey("accounts.User", on_delete=models.PROTECT)

    class Meta:
        unique_together = (("company", "number"),)


class Transfer(Owned):
    number = models.CharField(max_length=40)
    lot = models.ForeignKey(Lot, on_delete=models.PROTECT)
    destination = models.ForeignKey("inventory.Warehouse", on_delete=models.PROTECT)
    quantity = models.PositiveBigIntegerField()
    unit_cost = models.DecimalField(max_digits=20, decimal_places=6, default=0)
    status = models.CharField(max_length=20, default="draft")

    class Meta:
        unique_together = (("company", "number"),)


class StockCount(Owned):
    lot = models.ForeignKey(Lot, on_delete=models.PROTECT)
    expected = models.PositiveBigIntegerField()
    counted = models.PositiveBigIntegerField()
    reason = models.CharField(max_length=300)
    actor = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
