from django.db import models

from apps.common.models import Master


class Party(Master):
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=32, blank=True)
    terms_days = models.PositiveSmallIntegerField(default=0)
    address = models.CharField(max_length=300, blank=True)

    class Meta(Master.Meta):
        abstract = True


class Supplier(Party):
    pass


class Customer(Party):
    credit_limit = models.DecimalField(
        max_digits=18, decimal_places=2, null=True, blank=True
    )
