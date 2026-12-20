from django.db import models

from apps.organizations.models import Membership


class SavedReport(models.Model):
    membership = models.ForeignKey(Membership, on_delete=models.CASCADE)
    name = models.CharField(max_length=80)
    filters = models.JSONField()
    frequency = models.CharField(
        max_length=10,
        choices=[("manual", "Manual"), ("daily", "Daily"), ("weekly", "Weekly")],
    )
    next_run = models.DateField(null=True)
    last_run = models.DateField(null=True)

    class Meta:
        unique_together = (("membership", "name"),)
