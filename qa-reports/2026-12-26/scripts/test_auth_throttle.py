import os
import secrets
import subprocess
from pathlib import Path

import pytest
from django.core.management import call_command


@pytest.mark.django_db(transaction=True)
def test_signout_after_shared_auth_throttle(live_server, settings, monkeypatch):
    settings.DEBUG = True
    monkeypatch.setenv('DEMO_TRADERS_PASSWORD', secrets.token_urlsafe(24))
    monkeypatch.setenv('DEMO_SUPPLY_PASSWORD', secrets.token_urlsafe(24))
    call_command('seed_demo')
    from apps.organizations.models import Membership
    monkeypatch.setenv('QA_OWNER_USERNAME', Membership.objects.get(company__code='demo-traders', role='owner').user.username)
    root = Path(__file__).resolve().parents[3]
    subprocess.run(
        ['node', str(Path(__file__).with_name('auth-throttle.cjs'))],
        cwd=root / 'frontend',
        env={**os.environ, 'ERP_TEST_URL': live_server.url, 'QA_EVIDENCE': str(root / 'qa-reports' / '2026-12-26' / 'evidence')},
        timeout=90,
        check=True,
    )
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
    assert BlacklistedToken.objects.filter(token__user__username=os.environ['QA_OWNER_USERNAME']).exists()
