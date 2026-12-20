from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.common.orders import checked_lines, posting_lines
from apps.common.services import Conflict, next_number
from apps.finance.services import journal
from apps.inventory.services import release_stock, reserve_stock

from .models import Reservation, SalesOrder, Shipment, ShipmentLine


def check_credit(order, lines, override):
    from apps.finance.models import Invoice, InvoiceLine
    from apps.partners.models import Customer

    from .models import SalesOrderLine

    # Count outstanding debt, reserved commitments and unbilled shipments once.
    customer = Customer.objects.select_for_update().get(pk=order.customer_id)
    if customer.credit_limit is None or override:
        return
    invoices = Invoice.objects.filter(
        sale__customer=customer, reversed=False
    ).prefetch_related("credits", "allocations__payment")
    exposure = sum(max(0, invoice.outstanding) for invoice in invoices)
    exposure += sum(line.quantity * line.unit_price for line in lines)
    open_lines = SalesOrderLine.objects.filter(
        order__customer=customer, order__status__in=["confirmed", "partly_dispatched"]
    )
    exposure += sum(
        (line.quantity - line.dispatched) * line.unit_price for line in open_lines
    )
    billed = InvoiceLine.objects.filter(
        company_id=order.company_id, active=True, shipment_line__isnull=False
    ).values("shipment_line")
    pending = (
        ShipmentLine.objects.filter(order_line__order__customer=customer)
        .exclude(pk__in=billed)
        .select_related("order_line")
    )
    exposure += sum(row.quantity * row.order_line.unit_price for row in pending)
    if exposure > customer.credit_limit:
        raise Conflict(
            "Credit limit exceeded. Owner approval with a reason is required.",
            "credit_limit",
        )


def process_sale(company_id: int, pk: int, action: str, actor, data: dict) -> dict:
    order = get_object_or_404(
        SalesOrder.objects.select_for_update(), company_id=company_id, pk=pk
    )
    result = {"id": order.pk}
    open_order = order.status in ("confirmed", "partly_dispatched")
    if action == "backorder" and order.status == "draft":
        checked_lines(order, "customer")
        order.status = "backordered"
    elif action in ("confirm", "override") and order.status in ("draft", "backordered"):
        lines = checked_lines(order, "customer")
        if action == "override":
            from apps.common.orders import Reason

            form = Reason(data=data)
            form.is_valid(raise_exception=True)
            order.reason = form.validated_data["reason"]
        check_credit(order, lines, action == "override")
        for line in lines:
            reserve_stock(line)
            Reservation.objects.create(
                company_id=company_id, line=line, remaining=line.quantity
            )
        order.status = "confirmed"
        order.confirmed_at = timezone.now()
    elif action == "cancel" and (
        open_order or order.status in ("draft", "backordered")
    ):
        if open_order:
            for line in order.lines.select_related("reservation").order_by(
                "variant_id"
            ):
                reservation = line.reservation
                if reservation.remaining:
                    release_stock(line, reservation.remaining)
                    reservation.remaining = 0
                    reservation.save()
        order.status = "cancelled"
    elif action == "dispatch_stock" and open_order:
        lines = posting_lines(order, data)
        shipment = Shipment.objects.create(
            company_id=company_id,
            order=order,
            posted_by=actor,
            number=next_number(company_id, "SH"),
        )
        cost = 0
        for line, row in lines:
            qty = row["quantity"]
            reservation = line.reservation
            if qty > reservation.remaining:
                raise Conflict("Quantity exceeds reserved stock.", "over_dispatch")
            entry = ShipmentLine.objects.create(
                company_id=company_id, shipment=shipment, order_line=line, quantity=qty
            )
            release_stock(line, qty, entry)
            cost += qty * entry.stockmovement.unit_cost
            reservation.remaining -= qty
            reservation.save()
            line.dispatched += qty
            line.save(update_fields=["dispatched"])
        order.status = (
            "partly_dispatched"
            if Reservation.objects.filter(line__order=order, remaining__gt=0).exists()
            else "dispatched"
        )
        journal(company_id, actor, shipment.number, "Cost of sales", "Inventory", cost)
        result["document"] = shipment.number
    else:
        raise Conflict("Sales action is not available in this state.")
    order.save()
    return {**result, "status": order.status}


def deliver(
    company_id: int, pk: int, carrier_reference="", proof="", reason=""
) -> dict:
    shipment = get_object_or_404(
        Shipment.objects.select_for_update(), company_id=company_id, pk=pk
    )
    if shipment.delivered_at:
        raise Conflict("Delivery already confirmed.")
    if reason:
        shipment.failure = reason
        shipment.save(update_fields=["failure"])
        return {"id": shipment.pk, "status": "failed"}
    shipment.delivered_at = timezone.now()
    shipment.carrier_reference = carrier_reference
    shipment.proof = proof
    shipment.save()
    return {"id": shipment.pk, "status": "delivered"}
