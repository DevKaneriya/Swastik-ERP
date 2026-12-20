from django.db import models

from apps.common.models import Owned


class Employee(Owned):
    department = models.CharField(max_length=100, blank=True)
    designation = models.CharField(max_length=100, blank=True)
    email = models.EmailField(blank=True)
    exited_at = models.DateTimeField(null=True)
    name = models.CharField(max_length=150)
    staff_number = models.CharField(max_length=40)
    user = models.ForeignKey("accounts.User", null=True, on_delete=models.PROTECT)
    monthly_salary = models.DecimalField(max_digits=14, decimal_places=2)
    leave_days = models.PositiveIntegerField(default=12)
    active = models.BooleanField(default=True)

    class Meta:
        unique_together = (("company", "staff_number"), ("company", "user"))


class Holiday(Owned):
    date = models.DateField()
    name = models.CharField(max_length=100)

    class Meta:
        unique_together = (("company", "date"),)


class Attendance(Owned):
    break_minutes = models.PositiveIntegerField(default=0)
    original_start = models.DateTimeField(null=True)
    original_end = models.DateTimeField(null=True)
    original_break = models.PositiveIntegerField(null=True)
    correction = models.TextField(blank=True)
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT)
    start = models.DateTimeField()
    end = models.DateTimeField()

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(end__gt=models.F("start")), name="positive_shift"
            ),
        )


class Leave(Owned):
    half_day = models.BooleanField(default=False)
    afternoon = models.BooleanField(default=False)
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT)
    start = models.DateField()
    end = models.DateField()
    paid = models.BooleanField()
    status = models.CharField(max_length=16, default="pending")
    reviewer = models.ForeignKey("accounts.User", null=True, on_delete=models.PROTECT)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(end__gte=models.F("start")), name="valid_leave_dates"
            ),
        )


class Payslip(Owned):
    withholding = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    withholding_label = models.CharField(max_length=60, blank=True)
    withholding_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    allowance = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    deduction = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    adjustment_reason = models.CharField(max_length=300, blank=True)
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT)
    month = models.DateField()
    gross = models.DecimalField(max_digits=14, decimal_places=2)
    payable_days = models.DecimalField(max_digits=4, decimal_places=1)
    paid_leave = models.DecimalField(max_digits=4, decimal_places=1)
    unpaid_leave = models.DecimalField(max_digits=4, decimal_places=1)
    worked_minutes = models.PositiveIntegerField()
    net = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=12, default="draft")
    prepared_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT)

    class Meta:
        unique_together = (("employee", "month"),)
