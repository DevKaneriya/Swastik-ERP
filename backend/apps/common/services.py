import hashlib
import json
from collections.abc import Callable
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.request import Request

from .models import DocumentSequence, RequestRecord


class Conflict(APIException):
    status_code = 409
    default_code = "state_conflict"


def lock_sequence(company_id: int, kind: str) -> DocumentSequence:
    today = timezone.localdate(timezone=ZoneInfo("Asia/Kolkata"))
    year = today.year - int(today.month < settings.FINANCIAL_YEAR_START_MONTH)
    sequence, _ = DocumentSequence.objects.select_for_update().get_or_create(
        company_id=company_id, kind=kind, year=year
    )
    return sequence


def next_number(company_id: int, kind: str) -> str:
    sequence = lock_sequence(company_id, kind)
    sequence.last += 1
    sequence.save(update_fields=["last"])
    return f"{kind}-{sequence.year}-{sequence.last:05d}"


@transaction.atomic
def execute_once(
    request: Request, company_id: int, action: str, operation: Callable[[], dict]
) -> dict:
    key = request.headers.get("Idempotency-Key", "").strip()
    if not key or len(key) > 128:
        raise ValidationError("Supply an Idempotency-Key of 1 to 128 characters.")
    # Keep the resource and a canonical fingerprint, not a second copy of input data.
    body = json.dumps(request.data, sort_keys=True, separators=(",", ":"))
    payload = {
        "path": request.path,
        "digest": hashlib.sha256(body.encode()).hexdigest(),
    }
    record, new = RequestRecord.objects.select_for_update().get_or_create(
        company_id=company_id,
        actor=request.user,
        action=action,
        key=key,
        defaults={"payload": payload},
    )
    if not new:
        if record.payload != payload:
            raise Conflict("Key already used for another request.", "key_reused")
        request.replayed = True
        return record.result
    record.result = operation()
    record.save(update_fields=["result"])
    return record.result
