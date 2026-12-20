import pytest
from conftest import balance
from test_release import get, member, post, trade

from apps.finance.services import today
from apps.inventory.models import Lot

pytestmark = pytest.mark.django_db


def test_components_and_supplier_return(store):
    po, so = trade(store)
    rates = {
        "due_date": str(today()),
        "discount_rate": "10",
        "tax_rate": "18",
        "tax_label": "Example",
    }
    bill = post(store, "supplier-bills", {"order": po, **rates})["id"]
    assert get(store, f"supplier-bills/{bill}")["total"] == "10620.00"
    data = {"lot": Lot.objects.first().pk, "quantity": 3, "reason": "Wrong colour"}
    note = post(store, "debit-notes", data, key="return")
    assert post(store, "debit-notes", data, key="return") == note
    assert balance() == (67, 0, 67)
    assert get(store, f"supplier-bills/{bill}")["outstanding"] == "10301.40"
    post(store, f"supplier-bills/{bill}/reverse", {"reason": "oops"}, 409)
    post(store, "debit-notes", {**data, "quantity": 100}, 409)
    sale = post(store, "invoices", {"order": so, **rates})["id"]
    assert get(store, f"invoices/{sale}")["total"] == "4779.00"
    post(store, f"invoices/{sale}/reverse", {"reason": "oops"})
    totals = store.api.get(store.url + "reports/?kind=balance_sheet").json()["totals"]
    assert totals["assets"] == totals["liabilities_and_equity"]
    post(store, "journals/close", {"through": str(today())})
    post(store, "debit-notes", data, 409)
    assert balance() == (67, 0, 67)
    store.api.force_authenticate(member(store, "packer", "warehouse"))
    post(store, "debit-notes", data, 403)


def test_calendar_and_correction(store):
    store.api.force_authenticate(member(store, "hradmin", "hr"))
    staff = post(
        store,
        "employees",
        {"name": "Alex", "monthly_salary": 30000, "staff_number": "X"},
    )["id"]
    post(store, "holidays", {"name": "Holiday", "date": "2026-06-02"})
    shift = {
        "employee": staff,
        "start": "2026-06-04T09:00:00+05:30",
        "end": "2026-06-04T17:00:00+05:30",
        "break_minutes": 20,
    }
    punch = post(store, "attendance", shift)["id"]
    correction = {**shift, "break_minutes": 30, "reason": "Missed break"}
    post(store, f"attendance/{punch}/correct", correction)
    assert get(store, f"attendance/{punch}")["original_break"] == 20
    for start, end, half in [(1, 2, False), (3, 3, True)]:
        leave = post(
            store,
            "leave",
            {
                "employee": staff,
                "start": f"2026-06-0{start}",
                "end": f"2026-06-0{end}",
                "paid": False,
                "half_day": half,
            },
        )["id"]
        post(store, f"leave/{leave}/approve")
    slip = post(store, "payslips", {"employee": staff, "month": "2026-06-01"})["id"]
    row = get(store, f"payslips/{slip}")
    assert row["net"] == "28500.00" and row["worked_minutes"] == 450
    post(store, f"attendance/{punch}/correct", correction, 409)


def test_rfqs_catalogue_and_pricing(store):
    import base64
    from io import BytesIO

    from PIL import Image

    request = post(
        store,
        "rfqs",
        {
            "warehouse": store.warehouse,
            "quantity": 3,
            "deadline": str(today()),
            "variant": store.variant,
        },
    )["id"]
    data = {
        "request": request,
        "supplier": store.supplier,
        "price": "40",
        "lead_days": 5,
    }
    offer = post(store, "offers", data)["id"]
    post(store, "offers", data, 409)
    assert "120.00" in get(store, "rfqs")["results"][0]["comparison"]
    po = post(store, f"offers/{offer}/select")["id"]
    assert get(store, f"purchase-orders/{po}")["status"] == "draft"
    post(store, f"offers/{offer}/select", status=409)
    post(
        store,
        "prices",
        {
            "variant": store.variant,
            "amount": 12,
            "name": "Wholesale",
            "effective": str(today()),
        },
    )
    assert store.api.get(
        store.url + f"variants/{store.variant}/label/"
    ).content.startswith(b"%PDF")
    image = BytesIO()
    Image.new("RGB", (16, 16)).save(image, "PNG")
    photo = post(
        store,
        "photos",
        {
            "product": get(store, "products")["results"][0]["id"],
            "name": "test.png",
            "content": base64.b64encode(image.getvalue()).decode(),
        },
    )["id"]
    assert store.api.get(store.url + f"photos/{photo}/download/").content.startswith(
        bytes([255, 216])
    )


def test_advance_and_reconciliation(store):
    _, so = trade(store)
    post(
        store,
        "policies",
        {"effective": str(today()), "address": "Test", "tax_rate": 10},
    )
    advance = post(
        store,
        "advances",
        {"customer": store.customer, "amount": 200, "reference": "Prepaid"},
    )["id"]
    invoice = post(store, "invoices", {"order": so, "due_date": str(today())})["id"]
    post(
        store, f"advances/{advance}/allocate", {"invoice": invoice, "amount": 201}, 409
    )
    post(store, f"advances/{advance}/allocate", {"invoice": invoice, "amount": 100})
    assert get(store, f"invoices/{invoice}")["outstanding"] == "4850.00"
    post(
        store,
        f"payments/{advance}/reconcile",
        {"bank_reference": "123", "amount": 200, "cleared_on": str(today())},
    )
    post(store, f"payments/{advance}/reverse", {"reason": "void"}, 409)
    post(store, f"payments/{advance}/unmatch", {"reason": "correction"})
    post(store, f"payments/{advance}/reverse", {"reason": "void"}, 409)
    assert get(store, f"advances/{advance}")["remaining"] == "100.00"


def test_budget_and_manual_journal(store):
    from django.core.management import call_command

    data = {"category": "Travel", "amount": 300, "month": str(today().replace(day=1))}
    post(store, "budgets", data)
    post(store, "recurring-expenses", {**data, "description": "Pass"})
    call_command("run_expenses")
    call_command("run_expenses")
    rows = get(store, "expenses")
    assert rows["count"] == 1
    another = post(
        store, "expenses", {"category": "travel", "amount": 1, "description": "Taxi"}
    )["id"]
    store.api.force_authenticate(member(store, "books", "accountant"))
    post(store, "expenses/" + str(rows["results"][0]["id"]) + "/approve")
    post(store, f"expenses/{another}/approve", status=409)
    credit = post(store, "accounts", {"name": "Capital", "kind": "equity"})["id"]
    debit = post(store, "accounts", {"name": "Furniture", "kind": "asset"})["id"]
    entry = post(
        store,
        "manual-entries",
        {"debit": debit, "credit": credit, "reason": "Contribution", "amount": 500},
    )["id"]
    totals = store.api.get(store.url + "reports/?kind=balance_sheet").json()["totals"]
    assert totals["assets"] == totals["liabilities_and_equity"] == "500.00"
    post(store, f"manual-entries/{entry}/undo")
    post(store, f"manual-entries/{entry}/undo", status=409)


def test_nested_tasks(store):
    project = post(store, "projects", {"name": "Pilot", "budget": 500})["id"]
    target = post(
        store,
        "milestones",
        {"project": project, "name": "Go live", "due": "2027-03-01"},
    )["id"]
    body = {
        "project": project,
        "target": target,
        "title": "Work",
        "assignee": "operator",
        "due": "2027-02-01",
    }
    first = post(store, "tasks", body)["id"]
    child = post(store, "tasks", {**body, "parent": first})["id"]
    last = post(store, "tasks", {**body, "parent": child})["id"]
    post(store, f"tasks/{child}/complete", status=409)
    post(store, f"tasks/{last}/complete")
    assert get(store, f"milestones/{target}")["progress"] == "1/3"


def test_private_handoffs_bank_and_drilldown(store):
    from decimal import Decimal

    from test_release import payment

    _, so = trade(store)
    doc = post(store, "invoices", {"order": so, "due_date": str(today())})["id"]
    path = f"invoices/{doc}/"
    assert b"X-Unsent: 1" in get_content(store, path + "reminder/")
    assert get(store, path + "collection")["amount"] == "4500.00"
    ship = get(store, "shipments")["results"][0]["id"]
    assert get(store, f"shipments/{ship}/manifest")["items"][0]["sku"] == "BOTTLE-750"
    paid = payment(store, doc, 200)
    csv = (
        "number,bank_reference,cleared_on,direction,amount\n"
        + f"{paid['number']},A01,{today()},in,200\n"
    )
    assert post(store, "payments/statement", {"csv": csv})["created"] == 0
    assert not post(
        store, "payments/statement", {"csv": csv + csv.splitlines()[1], "confirm": True}
    )["valid"]
    assert (
        post(store, "payments/statement", {"csv": csv, "confirm": True})["created"] == 1
    )
    assert not post(store, "payments/statement", {"csv": csv, "confirm": True})["valid"]
    for metric, value in get(store, "journals/dashboard").items():
        rows = store.api.get(store.url + "journals/dashboard/?metric=" + metric).json()[
            "results"
        ]
        assert sum(Decimal(r["value"]) for r in rows) == Decimal(value)
    store.api.force_authenticate(member(store, "worker", "employee"))
    get(store, path + "reminder", 403)
    post(store, "payments/statement", {"csv": csv}, 403)


def get_content(store, path):
    response = store.api.get(store.url + path)
    assert response.status_code == 200
    return response.content


def test_split_day_and_withholding(store):
    post(
        store,
        "policies",
        {"effective": "2026-06-01", "address": "Test", "withholding_rate": 10},
    )
    store.api.force_authenticate(member(store, "people", "hr"))
    person = post(
        store,
        "employees",
        {"name": "Sam", "monthly_salary": 30000, "staff_number": "S"},
    )["id"]
    row = {
        "employee": person,
        "start": "2026-06-02",
        "end": "2026-06-02",
        "paid": False,
        "half_day": True,
    }
    leave = post(store, "leave", row)["id"]
    post(store, f"leave/{leave}/approve")
    shift = {
        "employee": person,
        "start": "2026-06-02T12:00:00+05:30",
        "end": "2026-06-02T17:00:00+05:30",
    }
    post(store, "attendance", shift)
    post(
        store,
        "attendance",
        {
            **shift,
            "start": "2026-06-02T09:00:00+05:30",
            "end": "2026-06-02T11:00:00+05:30",
        },
        409,
    )
    slip = post(store, "payslips", {"employee": person, "month": "2026-06-01"})["id"]
    data = get(store, f"payslips/{slip}")
    assert data["withholding"] == "2950.00" and data["net"] == "26550.00"


def test_reminder_scope_and_retry(store):
    from django.core.management import call_command

    post(store, "leads", {"name": "Prospect", "follow_up": str(today())})
    settings = {"tasks": False, "tickets": False, "leads": False}
    post(store, "preferences", settings)
    call_command("run_reminders")
    assert get(store, "notifications")["count"] == 0
    post(store, "preferences", {**settings, "leads": True})
    call_command("run_reminders")
    call_command("run_reminders")
    assert get(store, "notifications")["count"] == 1
    store.api.force_authenticate(member(store, "other"))
    assert get(store, "notifications")["count"] == 0
    assert get(store, "preferences")["count"] == 0
