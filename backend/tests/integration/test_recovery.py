"""Profile reads and restore a committed, disposable trading example."""

from io import StringIO
from time import perf_counter

import pytest
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from test_release import payment, post, trade

from apps.finance.reports import overview
from apps.finance.services import today


@pytest.mark.django_db(transaction=True)
def test_populated_restore(store, tmp_path):
    po, so = trade(store)
    invoice = post(store, "invoices", {"order": so, "due_date": str(today())})
    post(store, "supplier-bills", {"order": po, "due_date": str(today())})
    payment(store, invoice["id"], 2000)
    project = post(store, "projects", {"name": "Private test", "budget": "50"})["id"]
    post(
        store,
        "documents",
        {"project": project, "name": "test.txt", "content": "SGVsbG8="},
    )
    summary = overview(store.company.pk)
    assert summary["receivable"] == "2500.00" and summary["payable"] == "10000.00"
    assert summary["on_hand"] == "70" and summary["gross_profit"] == "1500.00"
    for endpoint in (
        "reports/?kind=receivables",
        "reports/?kind=stock",
        "journals/dashboard/",
    ):
        started = perf_counter()
        with CaptureQueriesContext(connection) as queries:
            response = store.api.get(store.url + endpoint)
        assert response.status_code == 200
        print(
            f"{endpoint}: {len(queries)} queries, {(perf_counter() - started) * 1000:.1f} ms"
        )
    output = StringIO()
    archive = tmp_path / "test.dump"
    call_command("backup_erp", str(archive), verify=True, stdout=output)
    assert "rows match" in output.getvalue()
    print(output.getvalue())
