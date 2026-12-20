from uuid import uuid4

import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import User
from apps.inventory.models import StockBalance
from apps.organizations.models import Branch, Company, Membership


@pytest.fixture
def owner():
    user = User.objects.create_user("operator", password="only-in-test-123")
    company = Company.objects.create(name="Demo Traders", code="traders")
    Membership.objects.create(user=user, company=company, role="owner")
    Branch.objects.create(company=company, name="Main")
    return user


class Store:
    def __init__(self, user):
        self.user = user
        self.company = user.membership_set.get().company
        self.url = f"/api/v1/companies/{self.company.pk}/"
        self.api = APIClient()
        self.api.credentials(
            HTTP_AUTHORIZATION="Bearer " + str(AccessToken.for_user(user))
        )
        self.unit = self.create("units", name="Each")
        self.warehouse = self.create(
            "warehouses", name="Main", branch=self.company.branch_set.get().pk
        )
        self.supplier = self.create("suppliers", name="Bottles Ltd")
        self.customer = self.create("customers", name="Customer", address="Original")
        self.variant = self.create(
            "products", name="Bottle", sku="BOTTLE-750", unit=self.unit
        )["variants"][0]

    def create(self, path, **body):
        r = self.api.post(self.url + path + "/", body, format="json")
        assert r.status_code == 201, r.data
        return r.data if path == "products" else r.data["id"]

    def order(self, purchase, qty, extra=None, price=None):
        route = "purchase-orders" if purchase else "sales-orders"
        party = {"supplier": self.supplier} if purchase else {"customer": self.customer}
        lines = [
            {
                "variant": self.variant,
                "quantity": qty,
                "unit_price": price or (100 if purchase else 150),
            }
        ]
        if extra:
            lines.append({"variant": extra, "quantity": 1, "unit_price": 80})
        r = self.api.post(
            self.url + route + "/",
            {**party, "warehouse": self.warehouse, "lines": lines},
            format="json",
        )
        assert r.status_code == 201, r.data
        return self.url + route + f"/{r.data['id']}/"

    def act(self, url, action, qty=None, key=None, status=200, body=None):
        if qty is not None:
            line = self.api.get(url).data["lines"][0]["id"]
            body = {"lines": [{"order_line": line, "quantity": qty}]}
        r = self.api.post(
            url + action + "/",
            body or {},
            format="json",
            HTTP_IDEMPOTENCY_KEY=key or str(uuid4()),
        )
        assert r.status_code == status, r.data
        return r.data

    def stock(self, qty, price=100):
        po = self.order(True, qty, price=price)
        self.act(po, "approve")
        self.act(po, "receive", qty)
        return po


@pytest.fixture
def store(owner):
    return Store(owner)


def balance():
    row = StockBalance.objects.get()
    return row.on_hand, row.reserved, row.available
