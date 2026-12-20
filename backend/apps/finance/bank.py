"""Preview bank CSV by ERP payment number. Only explicit confirmation writes."""

import csv
from io import StringIO

from rest_framework import serializers as s

from .models import Payment


class Statement(s.Serializer):
    csv = s.CharField(max_length=100000, trim_whitespace=False)
    confirm = s.BooleanField(default=False)


def compare(company, data, confirm, form):
    from zoneinfo import ZoneInfo

    from .services import today

    try:
        reader = csv.reader(StringIO(data.lstrip("\ufeff")), strict=True)
        header = next(reader)
        rows = list(reader)
    except (StopIteration, csv.Error) as exc:
        raise s.ValidationError("Invalid CSV file.") from exc
    if (
        header != ["number", "bank_reference", "cleared_on", "direction", "amount"]
        or not 1 <= len(rows) <= 200
        or any(len(row) != 5 for row in rows)
    ):
        raise s.ValidationError(
            "Supply 1–200 rows: number,bank_reference,cleared_on,direction,amount"
        )
    payments = Payment.objects.filter(
        company_id=company, number__in=[r[0].strip() for r in rows]
    ).order_by("id")
    if confirm:
        payments = payments.select_for_update()
    index = {p.number: p for p in payments}
    used = set(
        Payment.objects.filter(
            company_id=company, bank_reference__isnull=False
        ).values_list("bank_reference", flat=True)
    )
    changes = []
    seen = set()
    results = []
    for i, row in enumerate(rows, 2):
        number, ref, day, direction, amount = [v.strip() for v in row]
        ref = ref.upper()
        item = index.get(number)
        parsed = form(data={"bank_reference": ref, "cleared_on": day, "amount": amount})
        error = ""
        if not parsed.is_valid():
            error = "Invalid reference, amount or date"
        elif ref in used or number in seen:
            error = "Duplicate payment or reference"
        elif not item or item.reversed or item.bank_reference:
            error = "Missing, reversed or already matched payment"
        elif (
            direction != ("out" if item.outgoing else "in")
            or item.amount != parsed.validated_data["amount"]
        ):
            error = "Check amount and direction"
        elif (
            not item.created_at.astimezone(ZoneInfo("Asia/Kolkata")).date()
            <= parsed.validated_data["cleared_on"]
            <= today()
        ):
            error = "Invalid settlement date"
        else:
            item.bank_reference = ref
            item.cleared_on = parsed.validated_data["cleared_on"]
            changes.append(item)
        results.append(
            {
                "line": i,
                "number": number,
                "bank_reference": ref,
                "amount": amount,
                "direction": direction,
                "cleared_on": day,
                "error": error,
            }
        )
        seen.add(number)
        used.add(ref)
    valid = len(changes) == len(rows)
    if confirm and valid:
        from django.db import IntegrityError, transaction

        from apps.common.services import Conflict

        try:
            with transaction.atomic():
                Payment.objects.bulk_update(changes, ["bank_reference", "cleared_on"])
        except IntegrityError as exc:
            raise Conflict("Statement changed. Preview again.") from exc
    return {
        "results": results,
        "valid": valid,
        "created": len(changes) if confirm and valid else 0,
    }
