from django.db import models

from apps.common.models import Master, Owned


class Unit(Master):
    pass


class Product(Master):
    category = models.CharField(max_length=80, blank=True)
    brand = models.CharField(max_length=80, blank=True)


class Variant(Owned):
    low_stock = models.PositiveIntegerField(default=0)
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="variants"
    )
    barcode = models.CharField(max_length=80, null=True, blank=True)
    sku = models.CharField(max_length=80)
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT)
    active = models.BooleanField(default=True)

    class Meta:
        unique_together = (("company", "sku"), ("company", "barcode"))

    def __str__(self) -> str:
        return self.sku


class Price(Owned):
    variant = models.ForeignKey(Variant, on_delete=models.PROTECT)
    name = models.CharField(max_length=80)
    effective = models.DateField()
    amount = models.DecimalField(max_digits=16, decimal_places=2)

    class Meta:
        unique_together = (("variant", "name", "effective"),)


class Photo(Owned):
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    name = models.CharField(max_length=150)
    content = models.BinaryField()
