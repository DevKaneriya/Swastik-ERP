from django.db import migrations


def populate(apps, schema_editor):
    # Pre-batch dispatches had no known physical source. Consume opening layers
    # in receipt order for costing only, never invent historical picks.
    Balance = apps.get_model("inventory", "StockBalance")
    Lot = apps.get_model("inventory", "Lot")
    Movement = apps.get_model("inventory", "StockMovement")
    for stock in Balance.objects.all():
        remaining = int(stock.on_hand)
        for movement in Movement.objects.filter(
            balance=stock, receipt_line__isnull=False
        ).order_by("-id"):
            qty = min(remaining, int(movement.quantity))
            if not qty:
                break
            Lot.objects.create(
                company_id=stock.company_id,
                balance=stock,
                origin_id=movement.receipt_line_id,
                batch=f"Opening estimate {movement.pk}",
                quantity=qty,
            )
            remaining -= qty
        if remaining:
            raise ValueError(
                "Unreconciled opening stock; inspect movements before migrating."
            )


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0004_lot_pick_stockcount_stockreturn_transfer_and_more")
    ]
    operations = [migrations.RunPython(populate)]
