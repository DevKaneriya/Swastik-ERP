from io import BytesIO
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from django.http import HttpResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def invoice_pdf(invoice) -> HttpResponse:
    output = BytesIO()
    doc = SimpleDocTemplate(
        output,
        pagesize=A4,
        leftMargin=42,
        rightMargin=42,
        topMargin=52,
        bottomMargin=56,
        title=invoice.number,
    )
    styles = getSampleStyleSheet()

    def paragraph(text, style="BodyText"):
        return Paragraph(escape(str(text)), styles[style])

    title = "Supplier bill" if invoice.purchase_id else "Invoice"
    if invoice.reversed:
        title += " / REVERSED"
    story = [
        paragraph(invoice.issuer, "Heading2"),
        paragraph(invoice.issuer_address),
        paragraph(invoice.registration),
        paragraph(f"{title}   {invoice.number}", "Title"),
        paragraph(
            f"Issued: {invoice.created_at.astimezone(ZoneInfo('Asia/Kolkata')).date()}      Due: {invoice.due_date}      Currency: INR"
        ),
        Spacer(1, 14),
        paragraph(invoice.party, "Heading3"),
        paragraph(invoice.address),
        Spacer(1, 20),
    ]
    rows = [["SKU", "Units", "Unit price", "Amount"]]
    for line in invoice.lines.all():
        rows.append(
            [
                paragraph(line.sku),
                str(int(line.quantity)),
                f"{line.unit_price:,.2f}",
                f"{line.quantity * line.unit_price:,.2f}",
            ]
        )
    table = Table(rows, colWidths=[171, 60, 130, 145], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#185767")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, colors.lightgrey),
            ]
        )
    )
    paid = sum(
        (-a.amount if a.payment.is_refund else a.amount)
        for a in invoice.allocations.all()
        if not a.payment.reversed
    )
    credited = sum(c.amount for c in invoice.credits.all())
    story.extend(
        [
            table,
            Spacer(1, 20),
            paragraph(
                f"Discount ({invoice.discount_rate}%): INR {invoice.discount:,.2f}"
            ),
            paragraph(
                f"{invoice.tax_label} ({invoice.tax_rate}%): INR {invoice.tax:,.2f}"
            ),
            paragraph(f"Supplier debit notes: INR {invoice.debited:,.2f}")
            if invoice.purchase_id
            else Spacer(1, 1),
            paragraph(f"Total: INR {invoice.total:,.2f}", "Heading2"),
            paragraph(f"Net paid: INR {paid:,.2f}     Credits: INR {credited:,.2f}"),
            paragraph(f"Balance: INR {invoice.outstanding:,.2f}", "Heading2"),
            paragraph(invoice.footer),
        ]
    )

    def footer(canvas, doc):
        canvas.setFont("Helvetica", 9)
        canvas.drawString(44, 30, "Swastik ERP   /   Development example")
        canvas.drawRightString(550, 30, f"{invoice.number}    /    {doc.page}")

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    response = HttpResponse(output.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{invoice.number}.pdf"'
    response["Cache-Control"] = "private, no-store"
    return response
