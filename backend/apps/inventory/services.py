from decimal import ROUND_HALF_UP, Decimal, localcontext

from apps.common.services import Conflict
from apps.finance.services import today

from .models import Lot, Pick, StockBalance, StockMovement


def lock_balance(line) -> StockBalance:
    # All callers lock the parent document, then visit variants in ascending ID order.
    balance, _ = StockBalance.objects.select_for_update().get_or_create(
        company_id=line.company_id,
        warehouse_id=line.order.warehouse_id,
        variant_id=line.variant_id,
    )
    return balance


def add_units(stock: StockBalance, qty, price) -> None:
    with localcontext() as ctx:
        ctx.prec = 42
        value = stock.average_cost * stock.on_hand + price * qty
        stock.on_hand += qty
        if stock.on_hand >= 10**15:
            raise Conflict("Stock exceeds quantity limit.")
        stock.average_cost = (value / stock.on_hand).quantize(
            Decimal("0.000001"), rounding=ROUND_HALF_UP
        )
    stock.save()


def receive_stock(receipt_line, batch="", expires=None, held=0) -> None:
    line = receipt_line.order_line
    stock = lock_balance(line)
    qty = receipt_line.quantity
    if held > qty:
        raise Conflict("Hold exceeds receipt.")
    add_units(stock, qty, line.unit_price)
    Lot.objects.create(
        company_id=line.company_id,
        balance=stock,
        origin=receipt_line,
        batch=batch or receipt_line.receipt.number,
        quantity=int(qty),
        expires=expires,
        held=held,
    )
    StockMovement.objects.create(
        company_id=line.company_id,
        balance=stock,
        quantity=qty,
        unit_cost=line.unit_price,
        receipt_line=receipt_line,
    )


def reserve_stock(line) -> None:
    stock = lock_balance(line)
    if line.quantity > stock.available:
        raise Conflict(
            f"{line.variant.sku}: only {stock.available} available.",
            "insufficient_stock",
        )
    stock.reserved += line.quantity
    stock.save(update_fields=["reserved"])


def release_stock(line, qty: Decimal, shipment_line=None) -> None:
    stock = lock_balance(line)
    stock.reserved -= qty
    if shipment_line:
        remaining = int(qty)
        for lot in (
            stock.lots.select_for_update()
            .filter(quantity__gt=0)
            .order_by("expires", "id")
        ):
            if lot.expires and lot.expires < today():
                continue
            taken = min(remaining, lot.quantity - lot.held)
            if taken:
                Pick.objects.create(
                    company_id=line.company_id,
                    lot=lot,
                    shipment_line=shipment_line,
                    quantity=taken,
                )
                lot.quantity -= taken
                lot.save(update_fields=["quantity"])
                remaining -= taken
            if not remaining:
                break
        if remaining:
            raise Conflict("Not enough unexpired, released stock.")
        stock.on_hand -= qty
        StockMovement.objects.create(
            company_id=line.company_id,
            balance=stock,
            quantity=-qty,
            unit_cost=stock.average_cost,
            shipment_line=shipment_line,
        )
        if stock.on_hand == 0:
            stock.average_cost = 0
    stock.save()
