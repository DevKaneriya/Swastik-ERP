from datetime import timedelta
from math import ceil
from statistics import mean, median
from zoneinfo import ZoneInfo

from django.db.models import F, Sum
from django.db.models.functions import TruncDate

from apps.finance.models import Invoice, Journal, Payment
from apps.finance.services import money, today
from apps.inventory.models import StockBalance, StockMovement
from apps.people.models import Attendance, Payslip
from apps.purchasing.models import PurchaseOrderLine
from apps.work.models import Project
from apps.work.views import ProjectSerializer

IST = ZoneInfo("Asia/Kolkata")


def period(rows, field, params):
    rows = rows.annotate(day=TruncDate(field, tzinfo=IST))
    if params.get("start"):
        rows = rows.filter(day__gte=params["start"])
    if params.get("end"):
        rows = rows.filter(day__lte=params["end"])
    return rows


def invoices(company, kind, p):
    outgoing = kind == "payables"
    rows = Invoice.objects.filter(
        company_id=company, reversed=False, purchase__isnull=not outgoing
    )
    rows = period(rows, "created_at", p).filter(party__icontains=p.get("party", ""))
    if kind == "sales":
        rows = rows.prefetch_related(
            "credits__returned__pick", "lines__shipment_line__stockmovement"
        )
        for doc in rows:
            for line in doc.lines.all():
                returned = sum(
                    c.returned.quantity
                    for c in doc.credits.all()
                    if c.returned.pick.shipment_line_id == line.shipment_line_id
                )
                units = line.quantity - returned
                net = (
                    money(units * line.unit_price)
                    - line.discount
                    + money(line.discount * returned / line.quantity)
                )
                cost = money(units * line.shipment_line.stockmovement.unit_cost)
                yield {
                    "source": doc.number,
                    "party": doc.party,
                    "sku": line.sku,
                    "units": int(units),
                    "net": net,
                    "tax": str(line.tax - money(line.tax * returned / line.quantity)),
                    "cost": cost,
                    "margin": net - cost,
                }
        return
    for doc in rows.prefetch_related("allocations__payment", "credits").order_by(
        "due_date", "id"
    ):
        amount = doc.outstanding
        if amount <= 0:
            continue
        days = (today() - doc.due_date).days
        bucket = next(
            (
                b
                for n, b in [(0, "Current"), (30, "1-30"), (60, "31-60"), (90, "61-90")]
                if days <= n
            ),
            "90+",
        )
        yield {
            "source": doc.number,
            "party": doc.party,
            "due": doc.due_date,
            "aging": bucket,
            "amount": amount,
        }


def forecast(history: list[int], available: int, supply: int, lead: int) -> dict:
    # Backtest the last seven full days using only observations before each date.
    n = len(history)
    result = {
        "days": n,
        "ma_error": None,
        "baseline_error": None,
        "daily": None,
        "reorder": None,
    }
    if n < 21:
        return {**result, "evidence": "Need 21 completed days since first dispatch"}
    error = mean(abs(mean(history[i - 7 : i]) - history[i]) for i in range(n - 7, n))
    baseline = mean(abs(history[i - 1] - history[i]) for i in range(n - 7, n))
    result.update(ma_error=round(error, 2), baseline_error=round(baseline, 2))
    demand = mean(history[-7:])
    if not demand or error > baseline or error > demand / 2:
        return {
            **result,
            "evidence": "Zero demand, error above 50% or worse than last-day baseline",
        }
    return {
        **result,
        "daily": round(demand, 2),
        "reorder": max(0, ceil(demand * lead) - available - supply),
        "evidence": f"{lead} day lead time",
    }


def stock(company, kind, p):
    balances = (
        StockBalance.objects.filter(company_id=company)
        .select_related("warehouse__branch", "variant")
        .prefetch_related("lots")
    )
    if p.get("warehouse"):
        balances = balances.filter(warehouse_id=p["warehouse"])
    if p.get("branch"):
        balances = balances.filter(warehouse__branch_id=p["branch"])
    balances = balances.filter(variant__sku__icontains=p.get("sku", ""))
    movements = StockMovement.objects.filter(
        company_id=company, balance__in=balances
    ).annotate(day=TruncDate("occurred_at", tzinfo=IST))
    if kind == "stock":
        from collections import defaultdict

        totals = defaultdict(lambda: [0, 0, 0])
        for key, day, qty in movements.values_list("balance_id", "day", "quantity"):
            if p.get("end") and day > p["end"]:
                continue
            index = 0 if p.get("start") and day < p["start"] else (1 if qty > 0 else 2)
            totals[key][index] += int(qty)
        for b in balances:
            opening, received, issued = totals[b.pk]
            yield {
                "source": b.variant.sku,
                "warehouse": b.warehouse.name,
                "opening": opening,
                "incoming": received,
                "outgoing": -issued,
                "closing": opening + received + issued,
                "available_now": int(b.available),
            }
        return
    start = today() - timedelta(days=90)
    history = {}
    for row in (
        movements.filter(shipment_line__isnull=False, day__gte=start, day__lt=today())
        .values("balance_id", "day")
        .annotate(q=Sum("quantity"))
    ):
        history.setdefault(row["balance_id"], {})[row["day"]] = -int(row["q"])
    lead = p.get("lead", 7)
    supply = (
        PurchaseOrderLine.objects.filter(
            company_id=company,
            order__status__in=["approved", "partly_received"],
            order__promised_date__lte=today() + timedelta(days=lead),
        )
        .values("order__warehouse", "variant")
        .annotate(q=Sum(F("quantity") - F("received")))
    )
    pending = {(r["order__warehouse"], r["variant"]): int(r["q"]) for r in supply}
    for b in balances:
        daily = history.get(b.pk, {})
        days = (today() - min(daily, default=today())).days
        series = [daily.get(today() - timedelta(days=i), 0) for i in range(days, 0, -1)]
        incoming = pending.get((b.warehouse_id, b.variant_id), 0)
        yield dict(
            source=b.variant.sku,
            warehouse=b.warehouse.name,
            available=int(b.available),
            supply=incoming,
            **forecast(series, int(b.available), incoming, lead),
        )


def purchases(company, p):
    rows = (
        PurchaseOrderLine.objects.filter(
            company_id=company,
            order__supplier__name__icontains=p.get("party", ""),
            variant__sku__icontains=p.get("sku", ""),
        )
        .select_related("order__supplier", "variant")
        .prefetch_related("receiptline_set__invoiceline_set")
    )
    for line in period(rows, "order__created_at", p):
        billed = sum(
            l.quantity
            for receipt in line.receiptline_set.all()
            for l in receipt.invoiceline_set.all()
            if l.active
        )
        yield {
            "source": line.order.number,
            "supplier": line.order.supplier.name,
            "sku": line.variant.sku,
            "status": line.order.status,
            "ordered": int(line.quantity),
            "received": int(line.received),
            "billed": int(billed),
            "outstanding": int(line.quantity - line.received)
            if line.order.status in ("approved", "partly_received")
            else 0,
        }


def cash(company, p):
    rows = list(
        period(
            Payment.objects.filter(company_id=company, reversed=False), "created_at", p
        )
    )
    typical = median([r.amount for r in rows]) if len(rows) >= 3 else None
    for row in rows:
        flag = (
            f"Above 3 x median {typical}"
            if typical and row.amount > 3 * typical
            else ""
        )
        yield {
            "source": row.number,
            "date": row.day,
            "reference": row.reference,
            "incoming": 0 if row.outgoing else row.amount,
            "outgoing": row.amount if row.outgoing else 0,
            "review": flag,
        }


def postings(company, p):
    rows = Journal.objects.filter(company_id=company)
    if p.get("start"):
        rows = rows.filter(posting_date__gte=p["start"])
    if p.get("end"):
        rows = rows.filter(posting_date__lte=p["end"])
    return rows.order_by().values("debit", "credit").annotate(value=Sum("amount"))


def trial(company, p):
    from collections import defaultdict

    totals = defaultdict(lambda: [0, 0])
    for row in postings(company, p):
        totals[row["debit"]][0] += row["value"]
        totals[row["credit"]][1] += row["value"]
    for account, (debit, credit) in sorted(totals.items()):
        yield {
            "source": account,
            "debit": money(debit),
            "credit": money(credit),
            "net_debit": money(debit - credit),
        }


ASSETS = {"Input tax", "Bank", "Inventory", "Receivables", "In transit"}
LIABILITIES = {
    "Output tax",
    "Customer advances",
    "Payroll withholding payable",
    "Goods received not billed",
    "Payables",
    "Expense payable",
    "Salary payable",
}
INCOME = {"Sales", "Sales returns"}
EXPENSES = {
    "Purchase variance",
    "Cost of sales",
    "Stock variance",
    "Expenses",
    "Payroll expense",
}


def statement(company, kind, p):
    # Reversals are already opposite postings. Never filter out their originals.
    from apps.finance.models import Account

    custom = dict(
        Account.objects.filter(company_id=company).values_list("name", "kind")
    )
    earnings = 0
    for row in trial(company, p):
        name, net = row["source"], row["net_debit"]
        if name in INCOME | EXPENSES or custom.get(name) in ("income", "expense"):
            earnings -= net
            if kind == "profit_and_loss":
                yield {
                    "source": name,
                    "group": "Revenue"
                    if name in INCOME or custom.get(name) == "income"
                    else "Expense",
                    "profit": -net,
                }
        elif kind == "balance_sheet":
            if name not in ASSETS | LIABILITIES and name not in custom:
                from rest_framework.exceptions import ValidationError

                raise ValidationError(f"Unclassified account: {name}")
            yield {
                "source": name,
                "assets": net
                if name in ASSETS or custom.get(name) == "asset"
                else money(0),
                "liabilities_and_equity": -net
                if name in LIABILITIES or custom.get(name) in ("liability", "equity")
                else money(0),
            }
    if kind == "balance_sheet" and earnings:
        yield {
            "source": "Cumulative earnings",
            "assets": money(0),
            "liabilities_and_equity": money(earnings),
        }


def cash_flow(company, p):
    for row in postings(company, p).order_by("debit", "credit"):
        incoming = row["debit"] == "Bank"
        outgoing = row["credit"] == "Bank"
        if incoming != outgoing:
            yield {
                "source": row["credit"] if incoming else row["debit"],
                "incoming": row["value"] if incoming else money(0),
                "outgoing": row["value"] if outgoing else money(0),
                "net_change": row["value"] if incoming else -row["value"],
            }


def attendance(company, user, privileged, p):
    rows = Attendance.objects.filter(company_id=company).select_related("employee")
    if not privileged:
        rows = rows.filter(employee__user=user)
    for shift in period(rows, "start", p):
        minutes = (
            int((shift.end - shift.start).total_seconds() // 60) - shift.break_minutes
        )
        yield {
            "source": shift.employee.name,
            "date": shift.day,
            "minutes": minutes,
            "review": "Over 12 hours" if minutes > 720 else "",
        }


def people(company, user, privileged):
    rows = Payslip.objects.filter(company_id=company).select_related("employee")
    if not privileged:
        rows = rows.filter(employee__user=user)
    for row in rows:
        yield {
            "source": row.employee.name,
            "month": row.month,
            "minutes": row.worked_minutes,
            "paid_leave": row.paid_leave,
            "unpaid_leave": row.unpaid_leave,
            "net": row.net,
            "status": row.status,
        }


def work(company, user, request):
    for project in (
        Project.objects.filter(company_id=company, members=user)
        .prefetch_related("expense_set", "tasks__timeentry_set")
        .select_related("manager")
    ):
        data = ProjectSerializer(project, context={"request": request}).data
        yield dict(
            source=project.name,
            overdue=sum(
                t.status == "open" and t.due < today() for t in project.tasks.all()
            ),
            **{k: data[k] for k in ("budget", "cost") if k in data},
        )
