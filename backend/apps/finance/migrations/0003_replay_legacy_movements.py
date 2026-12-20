from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from django.db import migrations


def replay(apps, schema_editor):
    Journal = apps.get_model("finance", "Journal")
    Movement = apps.get_model("inventory", "StockMovement")
    for movement in Movement.objects.select_related(
        "receipt_line__receipt", "shipment_line__shipment"
    ).order_by("pk"):
        if movement.receipt_line_id:
            doc = movement.receipt_line.receipt
            debit, credit = "Inventory", "Goods received not billed"
        elif movement.shipment_line_id:
            doc = movement.shipment_line.shipment
            debit, credit = "Cost of sales", "Inventory"
        else:
            continue
        Journal.objects.create(
            company_id=movement.company_id,
            number=f"OPEN-{movement.pk}",
            source=f"{doc.number} / movement {movement.pk}",
            actor_id=doc.posted_by_id,
            posting_date=movement.occurred_at.astimezone(
                ZoneInfo("Asia/Kolkata")
            ).date(),
            debit=debit,
            credit=credit,
            amount=abs(movement.quantity * movement.unit_cost).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            ),
        )


class Migration(migrations.Migration):
    dependencies = [("finance", "0002_initial"), ("inventory", "0005_opening_lots")]
    operations = [migrations.RunPython(replay)]
