from django.shortcuts import get_object_or_404

from apps.common.commands import locked, require
from apps.common.services import next_number
from apps.finance.services import journal, today

from .models import (
    Lot,
    Pick,
    StockBalance,
    StockCount,
    StockMovement,
    StockReturn,
    Transfer,
    Warehouse,
)
from .services import add_units


def locked_lot(company: int, pk: int):
    # Every physical operation locks the warehouse balance before touching its lots.
    row = get_object_or_404(Lot, pk=pk, company_id=company)
    balance = locked(StockBalance, company, row.balance_id)
    return balance, locked(Lot, company, pk)


def hold(company: int, pk: int, held: int):
    _stock, lot = locked_lot(company, pk)
    require(held <= lot.quantity, "Hold exceeds lot quantity.")
    lot.held = held
    lot.save()
    return lot


def remove(stock, lot, quantity: int):
    require(
        quantity <= lot.quantity - lot.held and quantity <= stock.available,
        "Insufficient available stock.",
    )
    lot.quantity -= quantity
    lot.save()
    stock.on_hand -= quantity
    if not stock.on_hand:
        stock.average_cost = 0
    stock.save()


def transfer(company: int, actor, pk: int, action: str, counted: int | None = None):
    row = locked(Transfer, company, pk)
    qty = row.quantity
    if action == "approve" and row.status == "draft":
        row.status = "approved"
    elif action == "cancel" and row.status in ("draft", "approved"):
        row.status = "cancelled"
    elif action == "send" and row.status == "approved":
        stock, lot = locked_lot(company, row.lot_id)
        require(not lot.expires or lot.expires >= today(), "Expired batch.")
        require(row.destination.active, "Destination archived.")
        row.unit_cost = stock.average_cost
        remove(stock, lot, qty)
        StockMovement.objects.create(
            company_id=company,
            balance=stock,
            transfer=row,
            quantity=-qty,
            unit_cost=row.unit_cost,
        )
        journal(
            company,
            actor,
            row.number + " sent",
            "In transit",
            "Inventory",
            qty * row.unit_cost,
        )
        row.status = "in_transit"
    elif action == "receive" and row.status == "in_transit":
        require(
            counted == qty,
            "Count differs from dispatch. Investigate before closing this transfer.",
        )
        origin = row.lot
        stock, _ = StockBalance.objects.select_for_update().get_or_create(
            company_id=company,
            variant_id=origin.balance.variant_id,
            warehouse=row.destination,
        )
        add_units(stock, qty, row.unit_cost)
        lot, _ = Lot.objects.select_for_update().get_or_create(
            company_id=company,
            balance=stock,
            origin=origin.origin,
            defaults={"quantity": 0, "batch": origin.batch, "expires": origin.expires},
        )
        lot.quantity += qty
        lot.save()
        StockMovement.objects.create(
            company_id=company,
            balance=stock,
            transfer=row,
            quantity=qty,
            unit_cost=row.unit_cost,
        )
        journal(
            company,
            actor,
            row.number + " received",
            "Inventory",
            "In transit",
            qty * row.unit_cost,
        )
        row.status = "received"
    else:
        require(False, "Invalid transfer state.")
    row.save()
    return row


def create_transfer(company: int, lot: int, destination: int, quantity: int):
    source = get_object_or_404(Lot, company_id=company, pk=lot)
    target = get_object_or_404(
        Warehouse, company_id=company, pk=destination, active=True
    )
    require(source.balance.warehouse_id != destination, "Choose another warehouse.")
    return Transfer.objects.create(
        company_id=company,
        number=next_number(company, "TR"),
        lot=source,
        destination=target,
        quantity=quantity,
    )


def stock_return(
    company: int, actor, pick: int, quantity: int, quarantine: int, reason: str
):
    source = locked(Pick, company, pick)
    require(
        quantity <= source.quantity - source.returned and quarantine <= quantity,
        "Return exceeds shipped or inspected units.",
    )
    stock, lot = locked_lot(company, source.lot_id)
    cost = source.shipment_line.stockmovement.unit_cost
    record = StockReturn.objects.create(
        company_id=company,
        number=next_number(company, "RET"),
        actor=actor,
        pick=source,
        quantity=quantity,
        quarantine=quarantine,
        reason=reason,
    )
    source.returned += quantity
    source.save()
    lot.quantity += quantity
    lot.held += quarantine
    lot.save()
    add_units(stock, quantity, cost)
    StockMovement.objects.create(
        company_id=company,
        balance=stock,
        returned=record,
        quantity=quantity,
        unit_cost=cost,
    )
    journal(
        company, actor, record.number, "Inventory", "Cost of sales", quantity * cost
    )
    return record


def reconcile(company: int, actor, lot: int, counted: int, reason: str, expected: int):
    stock, batch = locked_lot(company, lot)
    require(batch.quantity == expected, "Count is stale; refresh before posting.")
    delta = counted - expected
    record = StockCount.objects.create(
        company_id=company,
        lot=batch,
        expected=expected,
        counted=counted,
        reason=reason,
        actor=actor,
    )
    cost = stock.average_cost or batch.origin.order_line.unit_price
    if delta < 0:
        require(
            counted >= batch.held and stock.on_hand + delta >= stock.reserved,
            "Count conflicts with held or reserved units.",
        )
        batch.quantity = counted
        stock.on_hand += delta
        if not stock.on_hand:
            stock.average_cost = 0
        stock.save()
    elif delta > 0:
        batch.quantity = counted
        add_units(stock, delta, cost)
    batch.save()
    if delta:
        StockMovement.objects.create(
            company_id=company,
            balance=stock,
            count=record,
            quantity=delta,
            unit_cost=cost,
        )
        accounts = (
            ("Inventory", "Stock variance")
            if delta > 0
            else ("Stock variance", "Inventory")
        )
        journal(company, actor, f"Count {record.pk}", *accounts, abs(delta) * cost)
    return record
