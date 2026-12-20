"""Exercise the compiled Angular application on pytest's isolated PostgreSQL database."""

import os
import secrets
import shutil
import subprocess
from pathlib import Path

from django.core.management import call_command

from apps.inventory.models import StockBalance
from apps.organizations.models import Company, Membership


def test_browser(live_server, settings, monkeypatch):
    settings.DEBUG = True
    settings.CSRF_COOKIE_SECURE = False
    password = secrets.token_urlsafe(28)
    monkeypatch.setenv("DEMO_TRADERS_PASSWORD", password)
    monkeypatch.setenv("DEMO_SUPPLY_PASSWORD", secrets.token_urlsafe(28))
    call_command("seed_demo")
    Membership.objects.create(
        user=Membership.objects.get(user__username="traders_owner").user,
        company=Company.objects.get(code="demo-supply"),
        role="owner",
    )
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    subprocess.run(
        [shutil.which("node"), "node_modules/@playwright/test/cli.js", "test"],
        cwd=frontend,
        env={**os.environ, "ERP_TEST_URL": live_server.url},
        check=True,
        timeout=150,
    )
    balance = StockBalance.objects.get()
    assert (balance.on_hand, balance.reserved, balance.available) == (70, 0, 70)
