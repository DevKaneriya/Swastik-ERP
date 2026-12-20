from decimal import Decimal

from django.db.models import F, Sum

from apps.inventory.models import StockBalance, Transfer
from apps.sales.models import ShipmentLine

from .models import Invoice, InvoiceLine, Journal
from .services import money, today


def aging(company: int):
    for invoice in Invoice.objects.filter(
        company_id=company, reversed=False
    ).prefetch_related("allocations__payment", "credits"):
        amount = invoice.outstanding
        if amount:
            days = (today() - invoice.due_date).days
            bucket = (
                "current"
                if days <= 0
                else "1-30"
                if days <= 30
                else "31-60"
                if days <= 60
                else "61-90"
                if days <= 90
                else "90+"
            )
            yield {
                "number": invoice.number,
                "party": invoice.party,
                "direction": "payable" if invoice.purchase_id else "receivable",
                "bucket": bucket,
                "amount": str(money(amount)),
            }


def overview(company: int) -> dict:
    balances = StockBalance.objects.filter(company_id=company).prefetch_related("lots")
    values = {}
    for row in (
        Journal.objects.filter(company_id=company)
        .values("debit", "credit")
        .annotate(total=Sum("amount"))
    ):
        for account, sign in [("debit", 1), ("credit", -1)]:
            name = row[account]
            values[name] = values.get(name, 0) + sign * row["total"]
    revenue = -values.get("Sales", 0) - values.get("Sales returns", 0)
    cost = values.get("Cost of sales", 0)
    debts = list(aging(company))

    def outstanding(direction):
        return sum(Decimal(r["amount"]) for r in debts if r["direction"] == direction)

    billed = InvoiceLine.objects.filter(
        company_id=company, active=True, shipment_line__isnull=False
    ).values("shipment_line")
    unbilled = (
        ShipmentLine.objects.filter(company_id=company)
        .exclude(pk__in=billed)
        .aggregate(value=Sum(F("quantity") * F("order_line__unit_price")))["value"]
    )
    totals = {
        "dispatched_unbilled": unbilled or 0,
        "receivable": outstanding("receivable"),
        "payable": outstanding("payable"),
        "revenue": revenue,
        "cost_of_sales": cost,
        "gross_profit": revenue - cost,
        "inventory_cost": sum(b.on_hand * b.average_cost for b in balances),
    }
    return {
        **{k: str(money(v)) for k, v in totals.items()},
        "on_hand": str(int(sum(b.on_hand for b in balances))),
        "available": str(int(sum(b.available for b in balances))),
        "in_transit": str(
            Transfer.objects.filter(company_id=company, status="in_transit").aggregate(
                q=Sum("quantity")
            )["q"]
            or 0
        ),
    }


def breakdown(company: int, metric: str):
    from rest_framework.exceptions import ValidationError

    if metric in ("receivable", "payable"):
        for row in aging(company):
            if row["direction"] == metric:
                yield {
                    "path": "invoices" if metric == "receivable" else "supplier-bills",
                    "source": row["number"],
                    "detail": row["party"],
                    "value": row["amount"],
                }
    elif metric in ("on_hand", "available", "inventory_cost"):
        for row in (
            StockBalance.objects.filter(company_id=company)
            .select_related("variant", "warehouse")
            .prefetch_related("lots")
        ):
            value = (
                row.on_hand * row.average_cost
                if metric == "inventory_cost"
                else int(getattr(row, metric))
            )
            yield {
                "path": "inventory/balances",
                "source": row.variant.sku,
                "detail": row.warehouse.name,
                "value": str(value),
            }
    elif metric == "in_transit":
        for row in Transfer.objects.filter(
            company_id=company, status="in_transit"
        ).select_related("destination"):
            yield {
                "path": "transfers",
                "source": row.number,
                "detail": row.destination.name,
                "value": row.quantity,
            }
    elif metric == "dispatched_unbilled":
        billed = InvoiceLine.objects.filter(
            company_id=company, active=True, shipment_line__isnull=False
        ).values("shipment_line")
        for row in (
            ShipmentLine.objects.filter(company_id=company)
            .exclude(pk__in=billed)
            .select_related("shipment", "order_line__variant")
        ):
            yield {
                "path": "shipments",
                "source": row.shipment.number,
                "detail": row.order_line.variant.sku,
                "value": str(money(row.quantity * row.order_line.unit_price)),
            }
    elif metric in ("revenue", "cost_of_sales", "gross_profit"):
        accounts = {"Sales", "Sales returns"} if metric != "cost_of_sales" else set()
        if metric != "revenue":
            accounts.add("Cost of sales")
        for row in Journal.objects.filter(company_id=company).order_by("-pk"):
            sign = int(row.credit in accounts) - int(row.debit in accounts)
            if sign:
                yield {
                    "path": "journals",
                    "source": row.number,
                    "detail": row.source,
                    "value": str(
                        row.amount * sign * (-1 if metric == "cost_of_sales" else 1)
                    ),
                }
    else:
        raise ValidationError("Unknown dashboard metric.")
