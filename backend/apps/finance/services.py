from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from django.utils import timezone

from apps.common.commands import locked, require
from apps.common.services import next_number
from apps.inventory.models import StockReturn
from apps.purchasing.models import PurchaseOrder, ReceiptLine
from apps.sales.models import SalesOrder, ShipmentLine

from .models import (
    Allocation,
    CreditNote,
    Invoice,
    InvoiceLine,
    Journal,
    Payment,
    PeriodLock,
)


def today():
    return timezone.localdate(timezone=ZoneInfo("Asia/Kolkata"))


def money(value) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def journal(
    company: int, actor, source: str, debit: str, credit: str, amount, **extra
) -> Journal:
    number = next_number(company, "JE")
    date = today()
    require(
        not PeriodLock.objects.filter(company_id=company, through__gte=date).exists(),
        "Posting period is locked.",
    )
    return Journal.objects.create(
        company_id=company,
        actor=actor,
        number=number,
        source=source,
        debit=debit,
        credit=credit,
        amount=money(amount),
        posting_date=date,
        **extra,
    )


def issue(
    company: int,
    actor,
    order: int,
    due_date,
    purchase=False,
    supplier_reference="",
    reviewed_total=None,
    discount_rate=0,
    tax_rate=None,
    tax_label=None,
) -> Invoice:
    parent = locked(PurchaseOrder if purchase else SalesOrder, company, order)
    if purchase:
        rows = ReceiptLine.objects.filter(company_id=company, receipt__order=parent)
        source = "receipt_line"
        party = parent.supplier
    else:
        rows = ShipmentLine.objects.filter(company_id=company, shipment__order=parent)
        source = "shipment_line"
        party = parent.customer
    billed = InvoiceLine.objects.filter(
        company_id=company, active=True, **{source + "__isnull": False}
    ).values(source)
    lines = list(rows.exclude(pk__in=billed).select_related("order_line__variant"))
    require(lines, "No unbilled fulfilment lines.")
    from apps.organizations.models import policy_for

    policy = policy_for(company, today())
    if tax_rate is None:
        tax_rate = policy.tax_rate if policy and not purchase else 0
    tax_label = tax_label or (policy.tax_label if policy else "Tax")
    gross = discount = tax = 0
    for line in lines:
        base = money(line.quantity * line.order_line.unit_price)
        line.discount = money(base * discount_rate / 100)
        line.tax = money((base - line.discount) * tax_rate / 100)
        gross += base
        discount += line.discount
        tax += line.tax
    total = gross - discount + tax
    require(max(gross, total) < 10**16, "Amount exceeds the document limit.")
    require(
        purchase or not (supplier_reference or reviewed_total is not None),
        "Supplier fields are for bills only.",
    )
    if reviewed_total is not None:
        require(
            supplier_reference and reviewed_total == total,
            "Supplier reference required and total must match unbilled receipts.",
        )
    invoice = Invoice.objects.create(
        supplier_reference=supplier_reference.strip().upper(),
        reference_supplier=party if supplier_reference else None,
        company_id=company,
        number=next_number(company, "BILL" if purchase else "INV"),
        actor=actor,
        issuer=parent.company.name,
        issuer_address=policy.address if policy else "",
        registration=policy.registration if policy else "",
        footer=policy.invoice_footer if policy else "",
        party=party.name,
        address=parent.address,
        total=total,
        discount_rate=discount_rate,
        tax_rate=tax_rate,
        tax_label=tax_label,
        discount=discount,
        tax=tax,
        due_date=due_date,
        **{("purchase" if purchase else "sale"): parent},
    )
    for row in lines:
        InvoiceLine.objects.create(
            company_id=company,
            invoice=invoice,
            sku=row.order_line.variant.sku,
            discount=row.discount,
            tax=row.tax,
            quantity=row.quantity,
            unit_price=row.order_line.unit_price,
            **{source: row},
        )
    debit, credit = (
        ("Goods received not billed", "Payables")
        if purchase
        else ("Receivables", "Sales")
    )
    journal(
        company,
        actor,
        invoice.number,
        debit,
        credit,
        gross if purchase else gross - discount,
    )
    if purchase and discount:
        journal(
            company,
            actor,
            invoice.number + " discount",
            "Payables",
            "Purchase variance",
            discount,
        )
    if tax:
        journal(
            company,
            actor,
            invoice.number + " tax",
            "Input tax" if purchase else "Receivables",
            "Payables" if purchase else "Output tax",
            tax,
        )
    return invoice


def pay(
    company: int, actor, reference: str, amount: Decimal, allocations: list
) -> Payment:
    require(
        sum(row["amount"] for row in allocations) == amount,
        "Allocations must equal the payment.",
    )
    invoices = {}
    parties = set()
    for row in sorted(allocations, key=lambda x: x["invoice"]):
        invoice = locked(Invoice, company, row["invoice"])
        require(
            invoice.pk not in invoices
            and not invoice.reversed
            and invoice.outstanding >= row["amount"],
            "Duplicate or excessive allocation.",
        )
        invoices[invoice.pk] = invoice
        parties.add(
            ("in", invoice.sale.customer_id)
            if invoice.sale_id
            else ("out", invoice.purchase.supplier_id)
        )
    require(len(parties) == 1, "Use one party and payment direction.")
    outgoing = parties.pop()[0] == "out"
    payment = Payment.objects.create(
        company_id=company,
        actor=actor,
        reference=reference,
        amount=amount,
        outgoing=outgoing,
        number=next_number(company, "PAY"),
    )
    for row in allocations:
        Allocation.objects.create(
            company_id=company,
            payment=payment,
            invoice=invoices[row["invoice"]],
            amount=row["amount"],
        )
    debit, credit = ("Payables", "Bank") if outgoing else ("Bank", "Receivables")
    journal(company, actor, payment.number, debit, credit, amount)
    return payment


def refund(company, actor, invoice, amount, reference):
    doc = locked(Invoice, company, invoice)
    require(
        doc.sale_id and not doc.reversed and -doc.outstanding >= amount,
        "Refund exceeds open customer credit.",
    )
    payment = Payment.objects.create(
        company_id=company,
        actor=actor,
        number=next_number(company, "REF"),
        outgoing=True,
        is_refund=True,
        amount=amount,
        reference=reference,
    )
    Allocation.objects.create(
        company_id=company, payment=payment, invoice=doc, amount=amount
    )
    journal(company, actor, payment.number, "Receivables", "Bank", amount)
    return payment


def reverse(document, actor, reason: str):
    require(not document.reversed, "Already reversed.")
    if isinstance(document, Invoice):
        require(
            not document.allocations.filter(payment__reversed=False).exists()
            and not document.credits.exists()
            and not document.debitnote_set.exists(),
            "Reverse settlements first.",
        )
        document.lines.update(active=False)
    else:
        require(not document.bank_reference, "Clear the bank match before reversal.")
        require(
            not document.customer_id or not document.allocations.exists(),
            "Applied advances cannot be reversed.",
        )
        for allocation in document.allocations.order_by("invoice_id"):
            invoice = locked(Invoice, document.company_id, allocation.invoice_id)
            require(
                document.is_refund
                or not invoice.allocations.filter(
                    payment__is_refund=True, payment__reversed=False
                ).exists(),
                "Reverse refunds before the original receipt.",
            )
    for component in Journal.objects.filter(
        company_id=document.company_id,
        source__in=[document.number + " tax", document.number + " discount"],
    ):
        journal(
            document.company_id,
            actor,
            "Reverse " + component.source,
            component.credit,
            component.debit,
            component.amount,
            reversal_of=component,
            reason=reason,
        )
    original = Journal.objects.get(
        company_id=document.company_id, source=document.number
    )
    journal(
        document.company_id,
        actor,
        "Reverse " + document.number,
        original.credit,
        original.debit,
        original.amount,
        reversal_of=original,
        reason=reason,
    )
    document.reversed = True
    document.save(update_fields=["reversed"])
    return document


def issue_credit(company: int, actor, returned: int):
    record = locked(StockReturn, company, returned)
    line = InvoiceLine.objects.filter(
        company_id=company, shipment_line=record.pick.shipment_line, active=True
    ).first()
    require(line is not None, "Bill the original shipment first.")
    invoice = locked(Invoice, company, line.invoice_id)
    require(
        not invoice.reversed
        and not CreditNote.objects.filter(returned=record).exists(),
        "Return already credited or invoice reversed.",
    )
    previous = sum(
        c.returned.quantity
        for c in invoice.credits.select_related("returned__pick")
        if c.returned.pick.shipment_line_id == line.shipment_line_id
    )
    net, tax = return_amounts(line, previous, record.quantity)
    amount = net + tax
    note = CreditNote.objects.create(
        company_id=company,
        actor=actor,
        number=next_number(company, "CN"),
        invoice=invoice,
        returned=record,
        amount=amount,
    )
    journal(company, actor, note.number, "Sales returns", "Receivables", net)
    if tax:
        journal(company, actor, note.number + " tax", "Output tax", "Receivables", tax)
    return note


def return_amounts(line, previous, quantity):
    # Delta of rounded cumulative credits makes the last partial return exact.
    require(previous + quantity <= line.quantity, "Return exceeds billed units.")

    def portion(value):
        return money(value * (previous + quantity) / line.quantity) - money(
            value * previous / line.quantity
        )

    return money(quantity * line.unit_price) - portion(line.discount), portion(line.tax)
