from datetime import timedelta

import pytest
from conftest import balance
from django.utils import timezone
from rest_framework.test import APIClient
from test_release import get, member, post

from apps.common.models import AuditEvent
from apps.inventory.models import Lot
from apps.organizations.models import Branch, Invitation, Membership

pytestmark = pytest.mark.django_db


def test_members_and_audit(store):
    owner = store.user.membership_set.get()
    post(store, f"members/{owner.pk}/change", {"role": "sales", "active": True}, 409)
    owner.refresh_from_db()
    assert owner.role == "owner"
    data = {
        "username": "invited",
        "role": "warehouse",
        "branch": store.company.branch_set.get().pk,
    }
    invitation = post(store, "invitations", data)
    client = APIClient()
    url = "/api/v1/auth/accept/"
    body = {"code": invitation["code"], "password": "Example-pass-249!s"}
    assert client.post(url, body).status_code == 200
    assert client.post(url, body).status_code == 404
    created = Membership.objects.get(user__username="invited")
    post(store, f"members/{created.pk}/change", {"role": "sales", "active": False})
    assert not Membership.objects.get(pk=created.pk).active
    another = post(store, "invitations", {**data, "username": "expired"})
    Invitation.objects.filter(pk=another["id"]).update(
        expires=timezone.now() - timedelta(seconds=1)
    )
    assert client.post(url, {**body, "code": another["code"]}).status_code == 404
    events = store.api.get(store.url + "audit-events/export/").content
    assert b"invite.accept" in events and b"members.change" in events
    assert (
        body["code"].encode() not in events and body["password"].encode() not in events
    )
    store.api.force_authenticate(created.user)
    get(store, "members", 404)


def test_restricted_branch(store):
    store.stock(10)
    branch = Branch.objects.create(company=store.company, name="Depot")
    user = member(store, "handler", "warehouse")
    Membership.objects.filter(user=user).update(branch=branch)
    order = store.order(True, 1)
    store.act(order, "approve")
    store.api.force_authenticate(user)
    for path in (
        "warehouses",
        "receipts",
        "purchase-orders",
        "inventory/balances",
        "lots",
        "inventory/movements",
    ):
        assert not get(store, path)["count"]
    assert get(store, "branches")["count"] == 1
    assert store.api.post(order + "receive/", {}, format="json").status_code == 404
    post(store, f"lots/{Lot.objects.get().pk}/hold", {"held": 2}, 404)
    assert store.api.get(store.url + "reports/?kind=stock").json()["results"] == []
    assert (
        b"BOTTLE"
        not in store.api.get(store.url + "reports/?kind=stock&download=csv").content
    )
    get(store, "audit-events", 403)


def test_credit_and_backorder(store):
    store.stock(10)
    response = store.api.patch(
        store.url + f"customers/{store.customer}/",
        {"credit_limit": "300.00"},
        format="json",
    )
    assert response.status_code == 200
    first = store.order(False, 2)
    store.act(first, "confirm", key="once")
    store.act(first, "confirm", key="once")
    assert AuditEvent.objects.filter(action__endswith=".confirm").count() == 1
    second = store.order(False, 1)
    store.act(second, "backorder")
    assert balance() == (10, 2, 8)
    store.act(second, "confirm", status=409)
    store.api.force_authenticate(member(store, "salesrep", "sales"))
    store.act(second, "override", body={"reason": "Ok"}, status=403)
    store.api.force_authenticate(store.user)
    store.act(second, "override", body={"reason": "Prepayment verified"})
    assert balance() == (10, 3, 7)


def test_sessions(store):
    client = APIClient()
    login = client.post(
        "/api/v1/auth/login/", {"username": "operator", "password": "only-in-test-123"}
    )
    client.credentials(HTTP_AUTHORIZATION="Bearer " + login.data["access"])
    url = "/api/v1/auth/sessions/"
    session = client.get(url).json()["results"][0]
    assert set(session) == {"id", "created_at", "expires_at"}
    assert client.post(url + str(session["id"]) + "/revoke/").status_code == 200
    assert client.post("/api/v1/auth/refresh/").status_code == 401


def test_catalogue_preview_atomic_import(store):
    rows = "name,sku,unit,category,brand\nCup,cup,Each,Crockery,Studio\n"
    assert post(store, "products/import", {"csv": rows})["created"] == 0
    invalid = rows + "Glass,CUP,Each,,\n"
    assert not post(store, "products/import", {"csv": invalid, "confirm": True})[
        "valid"
    ]
    assert get(store, "products")["count"] == 1
    assert (
        post(store, "products/import", {"csv": rows, "confirm": True})["created"] == 1
    )
    assert get(store, "products")["count"] == 2
    assert AuditEvent.objects.filter(action__endswith=".bulk_import").count() == 1


def test_lead_history_and_failed_shipment(store):
    lead = post(store, "leads", {"name": "Prospect", "source": "Referral"})["id"]
    path = f"leads/{lead}"
    post(store, path + "/follow", {"notes": "Callback", "follow_up": "2027-01-05"})
    post(store, path + "/lose", {"notes": "Declined"})
    post(store, path + "/convert", status=409)
    row = get(store, path)
    assert (
        row["stage"] == "lost"
        and "Callback" in row["notes"]
        and "Declined" in row["notes"]
    )
    store.stock(10)
    so = store.order(False, 2)
    store.act(so, "confirm")
    store.act(so, "dispatch", 2)
    shipment = get(store, "shipments")["results"][0]["id"]
    path = f"shipments/{shipment}"
    post(store, path + "/failed", {"reason": "Closed"})
    assert not get(store, path)["delivered_at"]
    post(store, path + "/deliver", {"carrier_reference": "C1", "proof": "Signed"})
    assert get(store, path)["proof"] == "Signed"
    post(store, path + "/failed", {"reason": "Closed"}, 409)
    assert balance() == (8, 0, 8)


def test_adjustments_and_exit(store):
    hr = member(store, "staffing", "hr")
    worker = member(store, "worker")
    store.api.force_authenticate(hr)
    key = post(
        store,
        "employees",
        {
            "name": "Worker",
            "username": "worker",
            "department": "Sales",
            "monthly_salary": "30000",
            "staff_number": "E1",
        },
    )["id"]
    data = {
        "employee": key,
        "month": "2026-06-01",
        "allowance": "200",
        "deduction": "50",
    }
    post(store, "payslips", data, 409)
    slip = post(store, "payslips", {**data, "adjustment_reason": "Travel and meals"})[
        "id"
    ]
    assert get(store, f"payslips/{slip}")["net"] == "30150.00"
    post(store, f"employees/{key}/exit")
    assert not get(store, f"employees/{key}")["active"]
    store.api.force_authenticate(worker)
    get(store, "employees", 404)


def test_password_invalidates_access(store):
    response = store.api.post(
        "/api/v1/auth/password/",
        {"current": "only-in-test-123", "replacement": "Updated-testing-123!"},
    )
    assert response.status_code == 200
    assert store.api.get("/api/v1/auth/sessions/").status_code == 401


def test_financial_statements(store):
    from test_release import payment, trade

    from apps.finance.services import today

    _, sale = trade(store)
    invoice = post(store, "invoices", {"order": sale, "due_date": str(today())})["id"]
    receipt = payment(store, invoice, 2000)
    url = store.url + "reports/?kind="

    def totals(kind):
        return store.api.get(url + kind).json()["totals"]

    assert totals("profit_and_loss") == {"profit": "1500.00"}
    assert totals("balance_sheet") == {
        "assets": "11500.00",
        "liabilities_and_equity": "11500.00",
    }
    assert totals("cash_flow")["net_change"] == "2000.00"
    post(store, f"payments/{receipt['id']}/reverse", {"reason": "Correction"})
    assert totals("cash_flow")["net_change"] == "0.00"
    assert totals("profit_and_loss&end=2000-01-01")["profit"] == "0.00"
    assert store.api.get(url + "balance_sheet&start=2020-01-01").status_code == 400
    store.api.force_authenticate(member(store, "restricted", "sales"))
    assert store.api.get(url + "balance_sheet&download=csv").status_code == 403


def test_private_recovery_code(store, settings):
    from io import StringIO

    from django.core.management import call_command

    code = call_command("recovery_code", "operator", stdout=StringIO())
    body = {
        "username": "operator",
        "code": code,
        "replacement": "Replaced-testing-123!",
    }
    url = "/api/v1/auth/reset/"
    client = APIClient()
    settings.PASSWORD_RESET_TIMEOUT = -1
    assert client.post(url, body).status_code == 400
    settings.PASSWORD_RESET_TIMEOUT = 1800
    assert client.post(url, body).status_code == 200
    assert client.post(url, body).status_code == 400
    assert store.api.get("/api/v1/auth/sessions/").status_code == 401


def test_project_task_tree_and_privacy(store):
    manager = member(store, "planner", "manager")
    outsider = member(store, "outsider")
    store.api.force_authenticate(manager)
    assert set(get(store, "project-clients")["results"][0]) == {"id", "name"}
    get(store, "customers", 403)
    project = post(
        store, "projects", {"name": "Pilot", "budget": 100, "client": store.customer}
    )["id"]
    data = {
        "project": project,
        "title": "Launch",
        "assignee": "planner",
        "due": "2027-02-01",
        "priority": "urgent",
        "milestone": "Release",
    }
    parent = post(store, "tasks", data)["id"]
    child = post(store, "tasks", {**data, "parent": parent, "title": "Test"})["id"]
    post(store, "tasks", {**data, "parent": parent, "depends_on": parent}, 404)
    post(store, f"tasks/{parent}/complete", status=409)
    post(store, f"tasks/{child}/comment", {"text": "Verified"})
    post(store, f"tasks/{child}/complete")
    post(store, f"tasks/{parent}/complete")
    assert get(store, f"projects/{project}")["progress"] == "2/2"
    assert "Verified" in get(store, f"tasks/{child}")["comments"]
    store.api.force_authenticate(outsider)
    post(store, f"tasks/{child}/comment", {"text": "Hidden"}, 404)
