"""Exercise a cross-role browser transaction against the isolated test database."""

import os
import secrets
import shutil
import subprocess
from decimal import Decimal
from pathlib import Path

from django.core.management import call_command

from apps.accounts.models import User
from apps.finance.models import CreditNote, Invoice, Payment
from apps.inventory.models import StockBalance
from apps.organizations.models import Company, Membership


def test_role_handoff(live_server, settings, monkeypatch):
    settings.DEBUG = True
    settings.CSRF_COOKIE_SECURE = False
    for name in ("DEMO_TRADERS_PASSWORD", "DEMO_SUPPLY_PASSWORD"):
        monkeypatch.setenv(name, secrets.token_urlsafe(28))
    call_command("seed_demo")
    company = Company.objects.get(code="demo-traders")
    monkeypatch.setenv("QA_COMPANY_ID", str(company.pk))
    monkeypatch.setenv(
        "QA_OTHER_COMPANY_ID", str(Company.objects.get(code="demo-supply").pk)
    )
    for role in ("warehouse", "sales", "accountant"):
        password = secrets.token_urlsafe(28)
        monkeypatch.setenv(f"QA_{role.upper()}_PASSWORD", password)
        user = User.objects.create_user(f"handoff_{role}", password=password)
        Membership.objects.create(user=user, company=company, role=role)
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    subprocess.run(
        [shutil.which("node"), "e2e/role-handoff.cjs"],
        cwd=frontend,
        env={**os.environ, "ERP_TEST_URL": live_server.url},
        check=True,
        timeout=150,
    )
    balance = StockBalance.objects.get(company=company, warehouse__name="Main")
    assert (balance.on_hand, balance.reserved, balance.available) == (
        Decimal(67),
        Decimal(0),
        Decimal(66),
    )
    assert StockBalance.objects.get(
        company=company, warehouse__name="Secondary"
    ).on_hand == Decimal(5)
    invoice = Invoice.objects.get(company=company, sale__isnull=False)
    assert invoice.total == Decimal(4500)
    assert invoice.outstanding == Decimal(-300)
    assert CreditNote.objects.get(company=company).amount == Decimal(300)
    assert Payment.objects.get(
        company=company, reference="HANDOFF-001"
    ).amount == Decimal(4500)
