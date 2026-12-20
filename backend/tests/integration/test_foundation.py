import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, transaction
from django.test import Client

from apps.accounts.models import User
from apps.organizations.models import Branch, Company, Membership

pytestmark = pytest.mark.django_db
URL = "/api/v1/companies/"
PASSWORD = "synthetic-demo-only-782!"


@pytest.fixture
def local(settings, monkeypatch) -> None:
    settings.DEBUG = True
    monkeypatch.setenv("DEMO_TRADERS_PASSWORD", PASSWORD)
    monkeypatch.setenv("DEMO_SUPPLY_PASSWORD", PASSWORD)


@pytest.fixture
def demo(local) -> None:
    call_command("seed_demo")


def test_public_health_and_private_list(client: Client) -> None:
    probe = client.get("/api/v1/health/")
    assert len(probe["X-Request-ID"]) == 32 and "no-store" in probe["Cache-Control"]
    assert connection.vendor == "postgresql"
    assert client.get("/api/v1/health/").json() == {"status": "ok"}
    assert client.get(URL).status_code == 401


@pytest.mark.parametrize(
    "username,code,other",
    [
        ("traders_owner", "demo-traders", "demo-supply"),
        ("supply_owner", "demo-supply", "demo-traders"),
    ],
)
def test_session_isolation(
    client: Client, demo, username: str, code: str, other: str
) -> None:
    assert client.login(username=username, password=PASSWORD)
    data = client.get(URL, {"page_size": 1}).json()
    assert data["count"] == 1
    assert data["next"] is None
    assert data["results"][0]["code"] == code
    assert client.get(URL, {"search": other}).json()["count"] == 0
    assert client.post(URL, {}).status_code == 405
    assert client.get("/admin/").status_code == 302


def test_revocation_applies_to_existing_session(client: Client, demo) -> None:
    user = User.objects.get(username="traders_owner")
    client.force_login(user)
    assert client.get(URL).json()["count"] == 1
    Membership.objects.filter(user=user).update(active=False)
    assert client.get(URL).json()["results"] == []
    user.is_active = False
    user.save()
    assert client.get(URL).status_code == 401


def test_inactive_link_cannot_borrow_another_owners_access(
    client: Client, demo
) -> None:
    user = User.objects.get(username="traders_owner")
    Membership.objects.create(
        user=user,
        company=Company.objects.get(code="demo-supply"),
        role=Membership.Role.SALES,
        active=False,
    )
    client.force_login(user)
    assert [row["code"] for row in client.get(URL).json()["results"]] == [
        "demo-traders"
    ]


def test_repeat_seed_preserves_password_and_revocation(demo, monkeypatch) -> None:
    Membership.objects.filter(user__username="traders_owner").update(active=False)
    monkeypatch.setenv("DEMO_TRADERS_PASSWORD", "changed-local-secret")
    call_command("seed_demo")
    for model in (User, Company, Branch, Membership):
        assert model.objects.count() == 2
    assert Membership.objects.filter(role=Membership.Role.OWNER).count() == 2
    assert Membership.objects.filter(active=True).count() == 1
    assert User.objects.get(username="traders_owner").check_password(PASSWORD)
    for company in Company.objects.all():
        assert company.branch_set.count() == company.memberships.count() == 1


def test_unique_membership(demo) -> None:
    link = Membership.objects.first()
    with pytest.raises(IntegrityError), transaction.atomic():
        Membership.objects.create(
            company=link.company, user=link.user, role=Membership.Role.SALES
        )


def test_missing_second_password_rolls_back(local, monkeypatch) -> None:
    monkeypatch.delenv("DEMO_SUPPLY_PASSWORD")
    with pytest.raises(CommandError, match="DEMO_SUPPLY_PASSWORD"):
        call_command("seed_demo")
    assert not Company.objects.exists()
    assert not User.objects.exists()


def test_seed_disabled_outside_debug(settings) -> None:
    settings.DEBUG = False
    with pytest.raises(CommandError, match="DEBUG"):
        call_command("seed_demo")


def test_admin_screens(admin_client: Client, demo) -> None:
    for model in (
        "accounts/user",
        "organizations/company",
        "organizations/branch",
        "organizations/membership",
    ):
        assert admin_client.get(f"/admin/{model}/").status_code == 200
    assert admin_client.get(URL).json()["count"] == 0


def test_seed_does_not_take_over_existing_company(local) -> None:
    Company.objects.create(code="demo-traders", name="Existing")
    with pytest.raises(CommandError, match="conflicts"):
        call_command("seed_demo")
    assert not User.objects.exists()


def test_browser_session_login(demo) -> None:
    client = Client(enforce_csrf_checks=True)
    assert client.get(URL).json()["code"] == "not_authenticated"
    login = "/api-auth/login/?next=/api/v1/companies/"
    assert client.get(login).status_code == 200
    data = {"username": "traders_owner", "password": PASSWORD}
    assert client.post(login, data).status_code == 403
    data["csrfmiddlewaretoken"] = client.cookies["csrftoken"].value
    assert client.post(login, data).status_code == 302
    assert client.get(URL).json()["results"][0]["name"] == "Demo Traders"
