import os

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import User
from apps.organizations.models import Branch, Company, Membership


def seed_company(code: str, name: str, username: str, password_key: str) -> None:
    if Membership.objects.filter(user__username=username, company__code=code).exists():
        return
    if (
        Company.objects.filter(code=code).exists()
        or User.objects.filter(username=username).exists()
    ):
        raise CommandError(f"Existing company or user conflicts with {code}.")

    password = os.environ.get(password_key)
    if not password:
        raise CommandError(f"Set {password_key} before creating {username}.")
    user = User(username=username)
    try:
        validate_password(password, user)
    except ValidationError as error:
        raise CommandError(f"{password_key}: {' '.join(error.messages)}") from error
    user.set_password(password)
    user.save()
    company = Company.objects.create(code=code, name=name)
    Branch.objects.create(company=company, name="Main")
    Membership.objects.create(user=user, company=company, role=Membership.Role.OWNER)


class Command(BaseCommand):
    help = (
        "Create two local demo companies without resetting credentials or permissions."
    )

    @transaction.atomic
    def handle(self, *args, **options) -> None:
        if not settings.DEBUG or settings.DATABASES["default"]["HOST"] not in {
            "127.0.0.1",
            "localhost",
            "::1",
        }:
            raise CommandError("Demo seeding requires DEBUG and a local database.")
        seed_company(
            "demo-traders", "Demo Traders", "traders_owner", "DEMO_TRADERS_PASSWORD"
        )
        seed_company(
            "demo-supply", "Demo Supply", "supply_owner", "DEMO_SUPPLY_PASSWORD"
        )
        self.stdout.write(self.style.SUCCESS("Demo setup complete."))
