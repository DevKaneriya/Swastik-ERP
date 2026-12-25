from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from conftest import balance
from django.conf import settings
from django.db import connections
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.catalog.models import Product
from apps.inventory.models import StockBalance, StockMovement
from apps.organizations.models import Branch, Company, Membership
from apps.purchasing.models import Receipt
from apps.sales.models import Reservation, Shipment

pytestmark = pytest.mark.django_db
AUTH = "/api/v1/auth/"


def test_login_refresh_logout_and_csrf(owner):
    client = APIClient(enforce_csrf_checks=True)
    login = {"username": owner.username, "password": "only-in-test-123"}
    assert client.post(AUTH + "login/", login).status_code == 403
    client.get(AUTH + "csrf/")

    def post(path, body=None):
        return client.post(
            AUTH + path + "/",
            body or {},
            format="json",
            HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value,
        )

    assert post("login", {**login, "password": "wrong"}).status_code == 401
    response = post("login", login)
    assert response.status_code == 200
    assert set(response.data) == {"access"}
    cookie = response.cookies["swastik_refresh"]
    assert cookie["max-age"] == settings.SESSION_DAYS * 24 * 60 * 60
    assert cookie["httponly"] and cookie["samesite"] == "Strict"
    old = cookie.value
    client.credentials(HTTP_AUTHORIZATION="Bearer " + response.data["access"])
    assert client.get(AUTH + "me/").data["username"] == owner.username
    assert client.get("/api/v1/companies/").data["results"][0]["role"] == "owner"
    for route in ("refresh", "logout"):
        assert client.post(AUTH + route + "/").status_code == 403
    assert post("refresh").status_code == 200
    new = client.cookies["swastik_refresh"].value
    assert old != new
    client.cookies["swastik_refresh"] = old
    assert post("refresh").status_code == 401
    client.cookies["swastik_refresh"] = new
    assert post("logout").status_code == 204
    client.cookies["swastik_refresh"] = new
    assert post("refresh").status_code == 401
    expired = AccessToken.for_user(owner)
    expired.set_exp(lifetime=timedelta(seconds=-1))
    client.credentials(HTTP_AUTHORIZATION="Bearer " + str(expired))
    assert client.get(AUTH + "me/").status_code == 401


def test_reference_journey(store):
    po = store.order(True, 100)
    store.act(po, "receive", 60, status=409)
    store.act(po, "approve")
    first = store.act(po, "receive", 60, key="first")
    assert store.act(po, "receive", 60, key="first") == first
    store.act(po, "receive", 41, status=409)
    store.act(po, "receive", 40, key="first", status=409)
    assert balance() == (60, 0, 60) and Receipt.objects.count() == 1
    store.act(po, "receive", 40)
    assert balance() == (100, 0, 100)
    so = store.order(False, 30)
    store.act(so, "confirm", key="confirm")
    store.act(so, "confirm", key="confirm")
    assert balance() == (100, 30, 70)
    store.act(so, "dispatch", 20, key="dispatch")
    store.act(so, "dispatch", 20, key="dispatch")
    assert balance() == (80, 10, 70)
    store.act(so, "dispatch", 11, status=409)
    store.act(so, "dispatch", 10)
    assert balance() == (70, 0, 70)
    shipment = store.url + f"shipments/{Shipment.objects.first().pk}/"
    store.act(shipment, "deliver")
    store.act(shipment, "deliver", status=409)
    assert balance() == (70, 0, 70)
    assert list(
        StockMovement.objects.order_by("pk").values_list("quantity", flat=True)
    ) == [60, 40, -20, -10]
    assert store.api.get(store.url + "inventory/movements/").data["count"] == 4
    assert store.api.get(store.url + "receipts/").data["count"] == 2
    assert store.api.get(store.url + "shipments/").data["count"] == 2


def test_cancel_remainder_and_cost(store):
    store.stock(50)
    store.stock(50, 120)
    assert StockBalance.objects.get().average_cost == 110
    so = store.order(False, 30)
    store.act(so, "confirm")
    store.act(so, "dispatch", 20)
    store.act(so, "cancel")
    store.act(so, "dispatch", 10, status=409)
    assert balance() == (80, 0, 80)
    assert Reservation.objects.get().remaining == 0
    assert StockMovement.objects.last().unit_cost == 110


def test_rollback_multiple_lines(store):
    other = store.create("products", name="Cap", sku="CAP", unit=store.unit)[
        "variants"
    ][0]
    po = store.order(True, 5, other)
    store.act(po, "approve")
    lines = store.api.get(po).data["lines"]
    store.act(
        po,
        "receive",
        body={"lines": [{"order_line": line["id"], "quantity": 2} for line in lines]},
        status=409,
    )
    assert not Receipt.objects.exists() and not StockMovement.objects.exists()
    store.stock(5)
    so = store.order(False, 2, other)
    assert store.act(so, "confirm", status=409)["code"] == "insufficient_stock"
    assert balance() == (5, 0, 5) and not Reservation.objects.exists()


def test_isolation_archive_and_roles(store):
    other = Company.objects.create(name="Other", code="other")
    branch = Branch.objects.create(company=other, name="Main")
    assert store.api.get(f"/api/v1/companies/{other.pk}/products/").status_code == 404
    assert (
        store.api.post(
            store.url + "warehouses/", {"branch": branch.pk, "name": "Other"}
        ).status_code
        == 400
    )
    products = store.url + "products/"
    assert store.api.get(products + "?search=750").data["count"] == 1
    assert (
        store.api.post(
            products, {"name": "Copy", "sku": "bottle-750", "unit": store.unit}
        ).status_code
        == 409
    )
    assert Product.objects.count() == 1
    so = store.order(False, 1)
    assert store.api.patch(so, {"lines": [{}]}, format="json").status_code == 400
    assert (
        store.api.patch(
            so,
            {
                "lines": [
                    {"variant": store.variant, "quantity": "1.5", "unit_price": "3"}
                ]
            },
            format="json",
        ).status_code
        == 400
    )
    store.stock(1)
    store.act(store.url + f"variants/{store.variant}/", "archive")
    store.act(so, "confirm", status=409)
    assert store.api.get(so).data["lines"][0]["sku"] == "BOTTLE-750"
    members = Membership.objects.filter(user=store.user)
    members.update(role="sales")
    assert store.api.get(store.url + "purchase-orders/").status_code == 403
    assert (
        "average_cost"
        not in store.api.get(store.url + "inventory/balances/").data["results"][0]
    )
    store.act(so, "dispatch", status=403)
    members.update(role="warehouse")
    assert "unit_price" not in store.api.get(so).data["lines"][0]
    members.update(active=False)
    assert store.api.get(so).status_code == 404


@pytest.mark.django_db(transaction=True)
def test_competing_for_last_unit(store):
    store.stock(1)
    orders = [store.order(False, 1) for _ in range(2)]
    start = Barrier(2)

    def confirm(url):
        try:
            api = APIClient()
            api.force_authenticate(store.user)
            start.wait(timeout=10)
            return api.post(
                url + "confirm/", {}, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4())
            ).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(confirm, orders)) == [200, 409]
    assert balance() == (1, 1, 0)


def test_two_companies_can_share_sku_but_not_references(store):
    company = Company.objects.create(code="supply", name="Demo Supply")
    Membership.objects.create(company=company, user=store.user, role="owner")
    other = f"/api/v1/companies/{company.pk}/"
    unit = store.api.post(other + "units/", {"name": "Each"}).data["id"]
    product = store.api.post(
        other + "products/",
        {"name": "Another bottle", "sku": "BOTTLE-750", "unit": unit},
    )
    assert product.status_code == 201
    variant = product.data["variants"][0]
    assert store.api.get(store.url + f"variants/{variant}/").status_code == 404
    assert store.api.get(store.url + "products/?search=Another").data["count"] == 0
    sales = store.url + "sales-orders/"
    data = {
        "warehouse": store.warehouse,
        "customer": store.customer,
        "lines": [{"variant": variant, "quantity": 1, "unit_price": 1}],
    }
    assert store.api.post(sales, data, format="json").status_code == 400
    assert store.api.get(sales).data["count"] == 0


def test_state_guards_and_numbering(store):
    po = store.order(True, 4)
    first = store.api.get(po).data
    assert first["number"].endswith("-00001")
    assert store.api.post(po + "approve/", {}, format="json").status_code == 400
    store.act(po, "reject", status=400)
    store.act(po, "reject", body={"reason": "Wrong price"})
    store.act(po, "approve", status=409)
    other = store.order(True, 4)
    assert store.api.get(other).data["number"].endswith("-00002")
    store.act(other, "approve")
    assert store.api.patch(other, {"promised_date": "2027-01-01"}).status_code == 409
    store.act(
        other,
        "receive",
        body={"lines": [{"order_line": first["lines"][0]["id"], "quantity": 1}]},
        status=400,
    )
    store.act(other, "receive", 1)
    store.act(other, "cancel", status=409)
    store.act(other, "close", body={"reason": "Supplier short"})
    store.act(other, "receive", 1, status=409)
    assert balance() == (1, 0, 1)


def test_archived_party_preserves_history(store):
    order = store.order(False, 2)
    customer = store.url + f"customers/{store.customer}/"
    assert store.api.patch(customer, {"address": "Changed"}).status_code == 200
    store.act(customer, "archive")
    assert store.api.get(order).data["address"] == "Original"
    assert store.api.get(customer).data["active"] is False
    assert store.api.get(store.url + "customers/?active=true").data["count"] == 0
    assert store.api.patch(order, {"customer": store.customer}).status_code == 400
    store.act(order, "confirm", status=409)


def test_warehouse_and_accountant_permissions(store):
    po = store.order(True, 1)
    so = store.order(False, 1)
    roles = Membership.objects.filter(user=store.user)
    roles.update(role="warehouse")
    store.act(po, "approve", status=403)
    roles.update(role="owner")
    store.act(po, "approve")
    roles.update(role="warehouse")
    store.act(po, "receive", 1)
    assert (
        "unit_cost"
        not in store.api.get(store.url + "inventory/movements/").data["results"][0]
    )
    roles.update(role="sales")
    store.act(so, "confirm")
    roles.update(role="accountant")
    store.act(so, "dispatch", status=403)
    assert store.api.post(store.url + "units/", {"name": "Box"}).status_code == 403
    roles.update(role="warehouse")
    store.act(so, "dispatch", 1)
    assert balance() == (0, 0, 0)
    assert StockBalance.objects.get().average_cost == 0


@pytest.mark.django_db(transaction=True)
def test_concurrent_duplicate_receipt(store):
    po = store.order(True, 10)
    store.act(po, "approve")
    line = store.api.get(po).data["lines"][0]["id"]
    barrier = Barrier(2)

    def receive(_):
        try:
            api = APIClient()
            api.force_authenticate(store.user)
            barrier.wait(timeout=10)
            result = api.post(
                po + "receive/",
                {"lines": [{"order_line": line, "quantity": 3}]},
                format="json",
                HTTP_IDEMPOTENCY_KEY="same",
            )
            assert result.status_code == 200
            return result.data
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.map(receive, range(2))
    assert a == b
    assert Receipt.objects.count() == StockMovement.objects.count() == 1
    assert balance() == (3, 0, 3)


def test_draft_retry_and_duplicate_variant(store):
    path = store.url + "purchase-orders/"
    line = {"variant": store.variant, "quantity": "10", "unit_price": "100.00"}
    data = {"supplier": store.supplier, "warehouse": store.warehouse, "lines": [line]}

    def create():
        return store.api.post(
            path, data, format="json", HTTP_IDEMPOTENCY_KEY="mobile-retry"
        )

    first = create()
    assert first.status_code == 201
    assert first.json() == create().json()
    assert store.api.get(path).data["count"] == 1
    line["quantity"] = "5"
    assert create().status_code == 409
    data["lines"].append(line)
    assert store.api.post(path, data, format="json").status_code == 400


def test_inactive_user_loses_refresh_and_access(owner):
    client = APIClient()
    token = client.post(
        AUTH + "login/",
        {"username": owner.username, "password": "only-in-test-123"},
        format="json",
    ).data["access"]
    owner.is_active = False
    owner.save()
    client.credentials(HTTP_AUTHORIZATION="Bearer " + token)
    assert client.get(AUTH + "me/").status_code == 401
    assert client.post(AUTH + "refresh/").status_code == 401
