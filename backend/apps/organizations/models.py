from django.conf import settings
from django.db import models


class Company(models.Model):
    code = models.SlugField(unique=True)
    name = models.CharField(max_length=150)

    def __str__(self) -> str:
        return self.name


class Branch(models.Model):
    company = models.ForeignKey(Company, on_delete=models.PROTECT)
    name = models.CharField(max_length=150)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["company", "name"], name="unique_branch_name_per_company"
            ),
        )

    def __str__(self) -> str:
        return f"{self.company} / {self.name}"


class Membership(models.Model):
    class Role(models.TextChoices):
        HR = "hr", "HR"
        EMPLOYEE = "employee", "Employee"
        MANAGER = "manager", "Manager"
        OWNER = "owner", "Owner"
        WAREHOUSE = "warehouse", "Warehouse operator"
        SALES = "sales", "Salesperson"
        ACCOUNTANT = "accountant", "Accountant"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    company = models.ForeignKey(
        Company, on_delete=models.PROTECT, related_name="memberships"
    )
    branch = models.ForeignKey(Branch, null=True, blank=True, on_delete=models.PROTECT)
    hr_access = models.BooleanField(default=False)
    role = models.CharField(max_length=20, choices=Role.choices)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["user", "company"], name="unique_user_company"
            ),
        )

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.branch_id and (
            self.role not in ("sales", "warehouse")
            or self.branch.company_id != self.company_id
        ):
            raise ValidationError(
                "Only sales and warehouse members can be assigned a branch of this company."
            )
        if (
            self.pk
            and (self.role != "owner" or not self.active)
            and Membership.objects.filter(
                pk=self.pk, active=True, role="owner"
            ).exists()
            and not Membership.objects.filter(
                company_id=self.company_id,
                active=True,
                role="owner",
                user__is_active=True,
            )
            .exclude(pk=self.pk)
            .exists()
        ):
            raise ValidationError("Keep at least one active owner.")

    def __str__(self) -> str:
        return f"{self.user} / {self.company}"


class Invitation(models.Model):
    company = models.ForeignKey(Company, on_delete=models.PROTECT)
    username = models.CharField(max_length=150)
    role = models.CharField(max_length=20, choices=Membership.Role.choices)
    branch = models.ForeignKey(Branch, null=True, on_delete=models.PROTECT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    expires = models.DateTimeField()
    used = models.BooleanField(default=False)
    revoked = models.BooleanField(default=False)


class Policy(models.Model):
    company = models.ForeignKey(Company, on_delete=models.PROTECT)
    effective = models.DateField()
    address = models.CharField(max_length=300)
    registration = models.CharField(max_length=80, blank=True)
    invoice_footer = models.CharField(max_length=240, blank=True)
    tax_label = models.CharField(max_length=40, default="Tax")
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    withholding_label = models.CharField(max_length=60, default="Withholding")
    withholding_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    class Meta:
        unique_together = (("company", "effective"),)


def policy_for(company, day):
    return (
        Policy.objects.filter(company_id=company, effective__lte=day)
        .order_by("-effective")
        .first()
    )
