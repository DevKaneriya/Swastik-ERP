"""Explicit, private hand-offs. Downloading never posts or sends a payment."""

from email.message import EmailMessage

from django.http import HttpResponse
from rest_framework.response import Response

from apps.common.commands import require

from .pdf import invoice_pdf


def payment_request(invoice):
    require(
        invoice.sale_id and invoice.outstanding > 0, "Choose an open sales invoice."
    )
    return Response(
        {
            "reference": invoice.number,
            "currency": "INR",
            "amount": str(invoice.outstanding),
            "due": invoice.due_date,
            "customer": invoice.party,
            "status": "draft",
        },
        headers={"Cache-Control": "private, no-store"},
    )


def reminder(invoice):
    require(
        invoice.sale_id and invoice.outstanding > 0, "Choose an open sales invoice."
    )
    msg = EmailMessage()
    msg["X-Unsent"] = "1"
    msg["Subject"] = f"Payment reminder: {invoice.number}"
    if invoice.sale.customer.email:
        msg["To"] = invoice.sale.customer.email
    msg.set_content(
        f"Hello {invoice.party},\n\nOur records show INR {invoice.outstanding} outstanding on {invoice.number}, due {invoice.due_date}. Please confirm payment status.\n\n{invoice.issuer}"
    )
    msg.add_attachment(
        invoice_pdf(invoice).content,
        maintype="application",
        subtype="pdf",
        filename=invoice.number + ".pdf",
    )
    return HttpResponse(
        msg.as_bytes(),
        content_type="message/rfc822",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": "attachment",
        },
    )
