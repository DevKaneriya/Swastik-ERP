from django.conf import settings
from django.db import models

from apps.organizations.models import Company


class Owned(models.Model):
    company = models.ForeignKey(Company, on_delete=models.PROTECT)

    class Meta:
        abstract = True


class Master(Owned):
    name = models.CharField(max_length=150)
    active = models.BooleanField(default=True)

    class Meta:
        abstract = True
        constraints = (
            models.UniqueConstraint(
                fields=["company", "name"], name="%(class)s_company_name"
            ),
        )

    def __str__(self) -> str:
        return self.name


class DocumentSequence(Owned):
    kind = models.CharField(max_length=8)
    year = models.PositiveIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = (("company", "kind", "year"),)


class AuditEvent(Owned):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=120)
    record = models.CharField(max_length=100)
    request_id = models.CharField(max_length=64)
    fields = models.CharField(max_length=500, blank=True)
    reason = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class RequestRecord(Owned):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=60)
    key = models.CharField(max_length=128)
    payload = models.JSONField()
    result = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = (("company", "actor", "action", "key"),)
