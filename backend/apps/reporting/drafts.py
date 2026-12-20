import re
from datetime import date
from io import BytesIO

from pypdf import PdfReader
from rest_framework.exceptions import ValidationError

from apps.finance.models import Invoice
from apps.purchasing.models import PurchaseOrder


def read_scan(data: bytes, suffix: str) -> str:
    import subprocess
    from pathlib import Path
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as folder:
        path = Path(folder) / ("invoice" + suffix)
        path.write_bytes(data)
        script = Path(__file__).with_name("read_scan.ps1")
        result = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-File",
                str(script),
                str(path),
            ],
            capture_output=True,
            timeout=30,
            check=True,
        )
        return result.stdout.decode("utf8").replace("\r", "")


def extract(upload, company: int) -> dict:
    if not 0 < upload.size <= 1048576:
        raise ValidationError("Upload up to 1 MiB.")
    data = upload.read()
    try:
        if data.startswith(b"%PDF-"):
            reader = PdfReader(BytesIO(data))
            if len(reader.pages) > 5:
                raise ValueError
            text = "\n".join(page.extract_text() for page in reader.pages)
            if not text.strip():
                text = read_scan(data, ".pdf")
        elif data.startswith(b"\x89PNG\r\n\x1a\n"):
            text = read_scan(data, ".png")
        elif data.startswith(b"\xff\xd8\xff"):
            text = read_scan(data, ".jpg")
        else:
            text = data.decode("utf-8-sig")
    except Exception as exc:
        raise ValidationError(
            "Use UTF-8 text or a PDF up to five pages. Scans need Windows OCR and readable pages."
        ) from exc

    def match(pattern):
        found = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        return found.group(1).strip() if found else ""

    number = match(r"\b(PO-\d{4}-\d+)\b").upper()
    reference = match(
        r"^(?:invoice|supplier bill|reference)(?: no\.?| number| #)?[ \t:#-]+([a-z0-9][\w./-]{0,99})[ \t]*$"
    ).upper()
    due = match(r"\bdue(?: date)?[ :]+(\d{4}-\d\d-\d\d)")
    if due:
        try:
            date.fromisoformat(due)
        except ValueError:
            due = ""
    total = match(
        r"^(?:grand )?total[ :]+(?:INR *|₹ *)?([\d,]+(?:\.\d{1,2})?)[ \t]*$"
    ).replace(",", "")
    if not re.fullmatch(r"\d{1,16}(?:\.\d{1,2})?", total):
        total = ""
    order = (
        PurchaseOrder.objects.filter(company_id=company, number=number)
        .select_related("supplier")
        .first()
    )
    duplicate = bool(
        order
        and reference
        and Invoice.objects.filter(
            company_id=company,
            reference_supplier=order.supplier,
            supplier_reference=reference,
            reversed=False,
        ).exists()
    )
    fields = {
        "order": order.pk if order else None,
        "supplier_reference": reference,
        "due_date": due,
        "reviewed_total": total,
    }
    return {
        **fields,
        "duplicate": duplicate,
        "supplier": order.supplier.name if order else None,
        "missing": [k for k, v in fields.items() if not v],
    }
