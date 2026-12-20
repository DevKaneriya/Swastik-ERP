from django.shortcuts import get_object_or_404

from apps.common.orders import Reason, checked_lines, posting_lines
from apps.common.services import Conflict, next_number
from apps.finance.services import journal
from apps.inventory.services import receive_stock

from .models import PurchaseOrder, Receipt, ReceiptLine


def process_purchase(company_id: int, pk: int, action: str, actor, data: dict) -> dict:
    order = get_object_or_404(
        PurchaseOrder.objects.select_for_update(), company_id=company_id, pk=pk
    )
    result = {"id": order.pk}
    if action == "approve" and order.status == "draft":
        checked_lines(order, "supplier")
        order.status = "approved"
    elif action == "reject" and order.status == "draft":
        form = Reason(data=data)
        form.is_valid(raise_exception=True)
        order.reason = form.validated_data["reason"]
        order.status = "rejected"
    elif action == "cancel" and order.status in ("draft", "approved"):
        order.status = "cancelled"
    elif action == "close" and order.status == "partly_received":
        form = Reason(data=data)
        form.is_valid(raise_exception=True)
        order.reason = form.validated_data["reason"]
        order.status = "closed"
    elif action == "receive" and order.status in ("approved", "partly_received"):
        lines = posting_lines(order, data)
        receipt = Receipt.objects.create(
            company_id=company_id,
            order=order,
            posted_by=actor,
            number=next_number(company_id, "GR"),
        )
        for line, row in lines:
            qty = row["quantity"]
            if qty > line.quantity - line.received:
                raise Conflict("Quantity exceeds outstanding purchase.", "over_receipt")
            entry = ReceiptLine.objects.create(
                company_id=company_id, receipt=receipt, order_line=line, quantity=qty
            )
            receive_stock(entry, row.get("batch"), row.get("expires"), row["held"])
            line.received += qty
            line.save(update_fields=["received"])
        order.status = (
            "received"
            if all(row.quantity == row.received for row in order.lines.all())
            else "partly_received"
        )
        journal(
            company_id,
            actor,
            receipt.number,
            "Inventory",
            "Goods received not billed",
            sum(row["quantity"] * line.unit_price for line, row in lines),
        )
        result["document"] = receipt.number
    else:
        raise Conflict("Purchase action is not available in this state.")
    order.save()
    return {**result, "status": order.status}
