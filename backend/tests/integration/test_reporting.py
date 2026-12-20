from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import load_workbook
from pypdf import PdfReader
from test_release import member, payment, post, trade

from apps.finance.models import Invoice
from apps.finance.services import today
from apps.purchasing.models import PurchaseOrder
from apps.reporting.reports import forecast

pytestmark = pytest.mark.django_db


def test_reports(store, settings):
    po, so = trade(store)
    data = {"order": so, "due_date": str(today())}
    invoice = post(store, "invoices", data)
    post(store, "supplier-bills", {**data, "order": po})
    payment(store, invoice["id"], 2000)
    url = store.url + "reports/"

    def report(kind, **params):
        response = store.api.get(url, {"kind": kind, **params})
        assert response.status_code == 200
        return response.json()

    assert report("receivables")["totals"]["amount"] == "2500.00"
    from apps.organizations.models import Company, Membership

    other = Company.objects.create(name="Other", code="other")
    Membership.objects.create(company=other, user=store.user, role="owner")
    foreign = f"/api/v1/companies/{other.pk}/reports/"
    assert (
        invoice["number"].encode()
        not in store.api.get(foreign, {"download": "csv"}).content
    )
    assert (
        store.api.get(foreign, {"kind": "stock", "warehouse": store.warehouse}).json()[
            "results"
        ]
        == []
    )
    assert store.api.get(url, {"kind": "cash", "sku": "none"}).status_code == 400
    assert report("payables")["totals"]["amount"] == "10000.00"
    assert report("sales")["totals"]["margin"] == "1500.00"
    assert report("purchases")["results"][0]["billed"] == 100
    assert report("cash")["totals"]["incoming"] == "2000.00"
    trial = report("trial")["totals"]
    assert trial["debit"] == trial["credit"] == "29500.00"
    assert report("attendance")["results"] == []
    assert report("stock")["results"][0]["closing"] == 70
    assert report("stock", warehouse=store.warehouse + 100)["results"] == []
    assert report("forecast")["results"][0]["reorder"] is None
    assert report("people")["results"] == report("work")["results"] == []
    assert report("receivables", party="unrelated")["totals"]["amount"] == "0.00"
    assert (
        store.api.get(url, {"start": "2026-03-01", "end": "2026-02-01"}).status_code
        == 400
    )
    for extension in ["csv", "pdf", "xlsx"]:
        response = store.api.get(url, {"download": extension})
        assert response.status_code == 200
        if extension == "pdf":
            assert (
                invoice["number"]
                in PdfReader(BytesIO(response.content)).pages[0].extract_text()
            )
        elif extension == "xlsx":
            assert (
                load_workbook(BytesIO(response.content)).active["A2"].value
                == invoice["number"]
            )
        else:
            assert invoice["number"].encode() in response.content

    def ask(q):
        return store.api.post(url + "ask/", {"question": q}, format="json")

    settings.ASSISTANT_ENABLED = False
    assert "disabled" in ask("Who still owes us money?").data["message"]
    settings.ASSISTANT_ENABLED = True
    answer = ask("Who still owes us money?").data
    assert answer["results"][0]["source"] == invoice["number"]
    assert answer["totals"]["amount"] == "2500.00"
    assert "2500" in ask("draft reminders").data["results"][0]["draft"]
    assert "No approved report" in ask("Post a payment").data["message"]
    store.api.force_authenticate(member(store, "seller", "sales"))
    assert ask("Who still owes us money?").status_code == 403
    assert store.api.get(url, {"download": "csv"}).status_code == 403


def test_review(store):
    po, _so = trade(store)
    number = PurchaseOrder.objects.get(pk=po).number

    def draft():
        text = f"Invoice: abc10\n{number}\nDue: 2027-02-01\nTotal: INR 10,000.00"
        return store.api.post(
            store.url + "reports/draft/",
            {"file": SimpleUploadedFile("bill.txt", text.encode())},
            format="multipart",
        ).data

    document = draft()
    assert not document["missing"] and not document["duplicate"]
    assert not Invoice.objects.exists()
    data = {
        k: document[k]
        for k in ("supplier_reference", "order", "due_date", "reviewed_total")
    }
    post(store, "supplier-bills", {**data, "reviewed_total": "9999"}, 409)
    post(store, "supplier-bills", data)
    assert draft()["duplicate"]


def test_saved_reports(store):
    from django.core.management import call_command

    from apps.work.models import Notification

    url = store.url + "reports/saved/"
    response = store.api.post(
        url,
        {"name": "Debts", "filters": {"kind": "receivables"}, "frequency": "daily"},
        format="json",
    )
    assert response.status_code == 200
    call_command("run_reports")
    call_command("run_reports")
    assert Notification.objects.count() == 1
    staff = member(store, "other", "sales")
    store.api.force_authenticate(staff)
    assert not store.api.get(url).data["results"]
    assert (
        store.api.delete(
            store.url + f"reports/{response.data['id']}/forget/"
        ).status_code
        == 404
    )
    assert (
        store.api.post(
            url,
            {"name": "Denied", "filters": {"kind": "cash"}, "frequency": "weekly"},
            format="json",
        ).status_code
        == 403
    )
    store.api.force_authenticate(store.user)
    assert (
        store.api.delete(
            store.url + f"reports/{response.data['id']}/forget/"
        ).status_code
        == 200
    )


def test_held_out():
    assert forecast([4] * 21, 7, 3, 5)["reorder"] == 10
    assert forecast([4] * 20 + [80], 0, 0, 5)["reorder"] is None
    assert forecast([0] * 21, 0, 0, 5)["reorder"] is None
