import os
import subprocess
import secrets
from pathlib import Path

import pytest
from django.core.management import call_command


@pytest.mark.django_db(transaction=True)
def test_extra_ui(live_server, settings, monkeypatch):
    settings.DEBUG = True
    monkeypatch.setenv('DEMO_TRADERS_PASSWORD', secrets.token_urlsafe(24))
    monkeypatch.setenv('DEMO_SUPPLY_PASSWORD', secrets.token_urlsafe(24))
    monkeypatch.setenv('QA_HR_PASSWORD', secrets.token_urlsafe(24))
    call_command('seed_demo')
    from apps.accounts.models import User
    from apps.organizations.models import Company, Membership
    monkeypatch.setenv('QA_OWNER_USERNAME', Membership.objects.get(company__code='demo-traders', role='owner').user.username)
    monkeypatch.setenv('QA_SUPPLY_USERNAME', Membership.objects.get(company__code='demo-supply', role='owner').user.username)
    hr = User.objects.create_user('ui_hr', password=os.environ['QA_HR_PASSWORD'])
    Membership.objects.create(user=hr, company=Company.objects.get(code='demo-traders'), role='hr')
    for role in ('manager', 'warehouse', 'sales', 'accountant', 'employee'):
        password = secrets.token_urlsafe(24)
        monkeypatch.setenv(f'QA_{role.upper()}_PASSWORD', password)
        user = User.objects.create_user(f'qa_{role}', password=password)
        Membership.objects.create(user=user, company=Company.objects.get(code='demo-traders'), role=role)
    monkeypatch.setenv('QA_ADMIN_PASSWORD', secrets.token_urlsafe(24))
    User.objects.create_superuser('qa_admin', password=os.environ['QA_ADMIN_PASSWORD'])
    root = Path(__file__).resolve().parents[3]
    subprocess.run(
        ['node', str(Path(__file__).with_name('extra-ui.cjs'))],
        cwd=root / 'frontend',
        env={**os.environ, 'ERP_TEST_URL': live_server.url, 'QA_EVIDENCE': str(root / 'qa-reports' / '2026-12-26' / 'evidence')},
        timeout=300,
        check=True,
    )
