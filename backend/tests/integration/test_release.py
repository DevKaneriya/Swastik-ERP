from datetime import timedelta
from importlib import import_module
from io import BytesIO
from uuid import uuid4

import pytest
from conftest import balance
from django.apps import apps
from pypdf import PdfReader

from apps.accounts.models import User
from apps.finance.models import Invoice, Journal, Payment
from apps.finance.services import today
from apps.inventory.models import Lot, Pick, StockBalance, StockMovement
from apps.organizations.models import Company, Membership
from apps.people.models import Payslip
from apps.sales.models import SalesOrder

pytestmark = pytest.mark.django_db


def post(store, path, data=None, status=None, key=None):
    response = store.api.post(
        store.url + path + "/",
        data or {},
        format="json",
        HTTP_IDEMPOTENCY_KEY=key or str(uuid4()),
    )
    assert response.status_code == (status or (200 if "/" in path else 201)), (
        response.data
    )
    return response.data


def get(store, path, status=200):
    response = store.api.get(store.url + path + "/")
    assert response.status_code == status, response.data
    return response.data


def member(store, name, role="employee", hr=False):
    user = User.objects.create_user(name)
    Membership.objects.create(company=store.company, user=user, role=role, hr_access=hr)
    return user


def trade(store):
    po = store.order(True, 100)
    store.act(po, "approve")
    store.act(po, "receive", 60)
    store.act(po, "receive", 40)
    so = store.order(False, 30)
    store.act(so, "confirm")
    store.act(so, "dispatch", 20)
    store.act(so, "dispatch", 10)
    return int(po.split("/")[-2]), int(so.split("/")[-2])


def payment(store, invoice, amount, **kwargs):
    return post(
        store,
        "payments",
        {
            "reference": "Demo",
            "amount": amount,
            "allocations": [{"invoice": invoice, "amount": amount}],
        },
        **kwargs,
    )


def test_release_reference_and_pdf(store, tmp_path):
    po, so = trade(store)
    data = {"order": so, "due_date": str(today() - timedelta(days=2))}
    assert get(store, "journals/dashboard")["dispatched_unbilled"] == "4500.00"
    invoice = post(store, "invoices", data)["id"]
    post(store, "invoices", data, 409)
    bill = post(store, "supplier-bills", {**data, "order": po})["id"]
    receipt = payment(store, invoice, 2000, key="rent")
    assert receipt == payment(store, invoice, 2000, key="rent")
    assert Payment.objects.count() == 1
    payment(store, invoice, 2501, status=409)
    assert get(store, "journals/dashboard") == {
        "dispatched_unbilled": "0.00",
        "on_hand": "70",
        "available": "70",
        "in_transit": "0",
        "receivable": "2500.00",
        "payable": "10000.00",
        "revenue": "4500.00",
        "cost_of_sales": "3000.00",
        "gross_profit": "1500.00",
        "inventory_cost": "7000.00",
    }
    assert {r["bucket"] for r in get(store, "journals/aging")["results"]} == {"1-30"}
    assert get(store, "payments")["results"][0]["allocations"][0]["number"].startswith(
        "INV-"
    )
    assert get(store, "invoices")["results"][0]["lines"][0]["document"].startswith(
        "SH-"
    )
    store.company.name = "Later name"
    store.company.save()
    pdf = store.api.get(store.url + f"invoices/{invoice}/pdf/")
    assert pdf.status_code == 200
    text = PdfReader(BytesIO(pdf.content)).pages[0].extract_text()
    assert "Demo Traders" in text and "Later name" not in text
    assert "BOTTLE-750" in text and "2,500.00" in text
    (tmp_path / "invoice.pdf").write_bytes(pdf.content)
    payment(store, invoice, 2500)
    payment(store, bill, 10000)
    assert get(store, "journals/aging")["results"] == []
    assert get(store, "payments")["count"] == 3
    pick = Pick.objects.first()
    returned = post(
        store,
        "returns",
        {"pick": pick.pk, "quantity": 2, "quarantine": 1, "reason": "Damage"},
    )
    assert balance() == (72, 0, 71)
    assert (
        get(store, "returns")["results"][0]["receipt"] == pick.lot.origin.receipt.number
    )
    post(store, "credit-notes", {"returned": returned["id"]})
    assert Invoice.objects.get(pk=invoice).outstanding == -300
    body = {"invoice": invoice, "reference": "Return settlement", "amount": "300"}
    refund = post(store, "refunds", body)
    assert Invoice.objects.get(pk=invoice).outstanding == 0
    post(store, "refunds", body, 409)
    post(store, f"refunds/{refund['id']}/reverse", {"reason": "Correction"})
    assert Invoice.objects.get(pk=invoice).outstanding == -300
    post(store, "credit-notes", {"returned": returned["id"]}, 409)
    post(
        store,
        "returns",
        {"pick": pick.pk, "quantity": 20, "quarantine": 0, "reason": "Duplicate"},
        409,
    )


def test_opening_layers_and_journal_replay(store):
    trade(store)
    # Simulate the pre-batch fixture: movements and balances, but no lots or ledger.
    Pick.objects.filter(company=store.company).delete()
    Lot.objects.filter(company=store.company).delete()
    Journal.objects.filter(company=store.company).delete()
    import_module("apps.inventory.migrations.0005_opening_lots").populate(apps, None)
    import_module("apps.finance.migrations.0003_replay_legacy_movements").replay(
        apps, None
    )
    assert (
        sum(
            lot.quantity
            for lot in Lot.objects.filter(batch__startswith="Opening estimate")
        )
        == 70
    )
    assert not Pick.objects.exists()
    assert Journal.objects.count() == 4
    totals = get(store, "journals/dashboard")
    assert totals["cost_of_sales"] == "3000.00"
    assert totals["inventory_cost"] == "7000.00"


def test_multiple_memberships_do_not_merge_finance_or_work(store):
    _, sale = trade(store)
    invoice = post(store, "invoices", {"order": sale, "due_date": str(today())})["id"]
    project = post(store, "projects", {"name": "Private", "budget": 400})["id"]
    document = post(
        store,
        "documents",
        {"project": project, "name": "private.txt", "content": "SGVsbG8="},
    )["id"]
    other = Company.objects.create(code="other", name="Other")
    Membership.objects.create(company=other, user=store.user, role="owner")
    store.url = f"/api/v1/companies/{other.pk}/"
    get(store, f"invoices/{invoice}/pdf", 404)
    get(store, f"documents/{document}/download", 404)
    payment(store, invoice, 10, status=404)
    assert not Payment.objects.exists()
    assert get(store, "journals/dashboard")["receivable"] == "0.00"
    assert b"Private" not in store.api.get(store.url + "projects/export/").content


def test_reversals_and_period_lock(store):
    _, so = trade(store)
    body = {"order": so, "due_date": str(today())}
    invoice = post(store, "invoices", body)
    original = Journal.objects.get(source=invoice["number"])
    paid = payment(store, invoice["id"], 300)
    reason = {"reason": "Correction"}
    reverse = f"invoices/{invoice['id']}/reverse"
    post(store, reverse, reason, 409)
    post(store, f"payments/{paid['id']}/reverse", reason)
    post(store, reverse, reason)
    reversal = Journal.objects.get(reversal_of=original)
    assert (reversal.debit, reversal.credit, reversal.amount) == (
        original.credit,
        original.debit,
        original.amount,
    )
    post(store, reverse, reason, 409)
    replacement = post(store, "invoices", body)
    post(store, "journals/close", {"through": str(today())})
    payment(store, replacement["id"], 500, status=409)
    assert Payment.objects.count() == 1
    assert get(store, "journals/dashboard")["receivable"] == "4500.00"


def test_lots_and_transfers(store):
    po = store.order(True, 10)
    store.act(po, "approve")
    line = store.api.get(po).data["lines"][0]["id"]
    for batch, expiry in [("Stale", -1), ("New", 2)]:
        store.act(
            po,
            "receive",
            body={
                "lines": [
                    {
                        "order_line": line,
                        "quantity": 5,
                        "expires": str(today() + timedelta(days=expiry)),
                        "batch": batch,
                    }
                ]
            },
        )
    assert balance() == (10, 0, 5)
    lot = Lot.objects.get(batch="New")
    post(store, f"lots/{lot.pk}/hold", {"held": 2})
    assert balance() == (10, 0, 3)
    so = store.order(False, 4)
    store.act(so, "confirm", status=409)
    dest = store.create(
        "warehouses", name="Depot", branch=store.company.branch_set.get().pk
    )
    transfer = post(
        store, "transfers", {"lot": lot.pk, "destination": dest, "quantity": 3}
    )["id"]
    post(store, f"transfers/{transfer}/approve")
    post(store, f"transfers/{transfer}/send")
    assert balance() == (7, 0, 0)
    assert get(store, "journals/dashboard")["in_transit"] == "3"
    post(store, f"transfers/{transfer}/receive", {"counted": 2}, status=409)
    assert get(store, "journals/dashboard")["in_transit"] == "3"
    post(store, f"transfers/{transfer}/receive", {"counted": 3})
    post(store, f"transfers/{transfer}/receive", {"counted": 3}, status=409)
    assert sum(s.on_hand for s in StockBalance.objects.all()) == 10
    moved = Lot.objects.get(balance__warehouse_id=dest)
    assert moved.origin_id == lot.origin_id and moved.expires == lot.expires
    post(
        store,
        "counts",
        {"lot": moved.pk, "counted": 2, "expected": 3, "reason": "Count"},
    )
    assert sum(m.quantity for m in StockMovement.objects.all()) == 9
    assert get(store, "inventory/movements")["count"] == 5
    assert (
        store.api.patch(
            store.url + f"variants/{store.variant}/", {"barcode": "ABC"}
        ).status_code
        == 200
    )
    assert store.api.get(store.url + "variants/?search=ABC").data["count"] == 1


def test_crm_expenses_and_access(store):
    lead = post(store, "leads", {"name": "Prospect"})["id"]
    customer = post(store, f"leads/{lead}/convert")["id"]
    post(store, f"leads/{lead}/convert", status=409)
    quote = post(
        store,
        "quotes",
        {
            "customer": customer,
            "warehouse": store.warehouse,
            "expires": str(today()),
            "lines": [{"variant": store.variant, "quantity": 4, "unit_price": 25}],
        },
    )["id"]
    post(store, f"quotes/{quote}/approve")
    post(store, f"quotes/{quote}/convert")
    post(store, f"quotes/{quote}/convert", status=409)
    assert SalesOrder.objects.count() == 1
    exp = post(store, "expenses", {"amount": 20, "description": "Fuel"})["id"]
    post(store, f"expenses/{exp}/approve", status=409)
    store.api.force_authenticate(member(store, "bookkeeper", "accountant"))
    post(store, f"expenses/{exp}/approve")
    post(store, f"expenses/{exp}/reimburse")
    post(store, f"expenses/{exp}/reimburse", status=409)
    store.api.force_authenticate(member(store, "sales", "sales"))
    post(store, "payments", {}, 403)
    get(store, "journals/dashboard", 403)


def test_payroll_and_privacy(store):
    hr = member(store, "personnel", "hr")
    employee = member(store, "employee")
    other = member(store, "colleague")
    store.api.force_authenticate(hr)
    person = post(
        store,
        "employees",
        {
            "name": "Casey",
            "username": "employee",
            "staff_number": "E1",
            "monthly_salary": "30000",
        },
    )["id"]
    store.api.force_authenticate(employee)
    shift = {
        "employee": person,
        "start": "2026-06-01T22:00:00+05:30",
        "end": "2026-06-02T06:00:00+05:30",
    }
    post(store, "attendance", shift)
    post(store, "attendance", shift, 409)
    leave = {
        "employee": person,
        "start": "2026-06-03",
        "end": "2026-06-04",
        "paid": False,
    }
    key = post(store, "leave", leave)["id"]
    post(store, "leave", leave, 409)
    post(store, f"leave/{key}/approve", status=403)
    store.api.force_authenticate(hr)
    post(store, f"leave/{key}/approve")
    post(store, f"leave/{key}/approve", status=409)
    data = {"employee": person, "month": "2026-06-01"}
    slip = post(store, "payslips", data)["id"]
    post(store, "payslips", data, 409)
    post(store, f"leave/{key}/cancel", status=409)
    assert Payslip.objects.get().net == 28000
    store.api.force_authenticate(store.user)
    get(store, f"payslips/{slip}", 404)
    Membership.objects.filter(user=store.user).update(hr_access=True)
    post(store, f"payslips/{slip}/finalize")
    post(store, f"payslips/{slip}/pay")
    store.api.force_authenticate(employee)
    assert get(store, f"payslips/{slip}")["worked_minutes"] == 480
    assert (
        store.api.get(store.url + "reports/?kind=people").json()["totals"]["net"]
        == "28000.00"
    )
    store.api.force_authenticate(other)
    assert get(store, "payslips")["count"] == 0
    assert store.api.get(store.url + "reports/?kind=people").json()["results"] == []
    assert (
        b"Casey"
        not in store.api.get(
            store.url + "reports/?kind=attendance&download=csv"
        ).content
    )
    get(store, f"payslips/{slip}", 404)


def test_operations_and_private_files(store):
    staff = member(store, "staff")
    outsider = member(store, "other")
    project = post(
        store, "projects", {"name": "=formula", "budget": 500, "members": "staff"}
    )["id"]
    task = post(
        store,
        "tasks",
        {
            "title": "Stock check",
            "project": project,
            "assignee": "staff",
            "due": str(today()),
        },
    )["id"]
    data = {"project": project, "name": "check.txt", "content": "SGVsbG8="}
    file = post(store, "documents", data)["id"]
    update = {"previous": file, "name": "revision.txt", "content": "SGVsbG8="}
    revision = post(store, "documents", update)
    assert get(store, f"documents/{revision['id']}")["version"] == 2
    post(store, "documents", update, 409)
    store.api.force_authenticate(outsider)
    assert get(store, "documents")["count"] == 0
    get(store, f"documents/{file}/download", 404)
    post(store, "documents", data, 404)
    get(store, "projects/export", 403)
    store.api.force_authenticate(staff)
    assert store.api.get(store.url + f"documents/{file}/download/").content == b"Hello"
    assert get(store, "notifications")["count"] == 2
    post(store, f"tasks/{task}/complete")
    entry = post(store, "time-entries", {"task": task, "minutes": 90})["id"]
    ticket = post(
        store,
        "tickets",
        {
            "subject": "Check",
            "description": "Verify",
            "assigned_to": store.user.username,
        },
    )["id"]
    store.api.force_authenticate(store.user)
    post(
        store,
        "ticket-messages",
        {"ticket": ticket, "text": "internal note", "internal": True},
    )
    post(store, "ticket-messages", {"ticket": ticket, "text": "public reply"})
    store.api.force_authenticate(staff)
    assert [m["text"] for m in get(store, "ticket-messages")["results"]] == [
        "public reply"
    ]
    post(
        store,
        "ticket-messages",
        {"ticket": ticket, "text": "secret", "internal": True},
        403,
    )
    store.api.force_authenticate(store.user)
    post(store, f"tickets/{ticket}/resolve", {"resolution": "Done"})
    post(store, f"time-entries/{entry}/approve", {"rate": "100"})
    assert get(store, "projects")["results"][0]["cost"] == "150.00"
    assert b"'=formula" in store.api.get(store.url + "projects/export/").content
