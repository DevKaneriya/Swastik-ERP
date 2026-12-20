from decimal import Decimal
from zoneinfo import ZoneInfo

from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.commands import CommandViewSet, command, require
from apps.common.orders import Reason
from apps.common.services import lock_sequence

from .bank import Statement, compare
from .models import (
    Allocation,
    CreditNote,
    Invoice,
    InvoiceLine,
    Journal,
    Payment,
    PeriodLock,
)
from .pdf import invoice_pdf
from .reports import aging, overview
from .services import issue, issue_credit, pay, refund, reverse, today


class Issue(serializers.Serializer):
    tax_label = serializers.CharField(max_length=40, required=False)
    tax_rate = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, max_value=100, required=False
    )
    discount_rate = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, max_value=100, default=0
    )
    supplier_reference = serializers.CharField(
        max_length=100, required=False, allow_blank=True
    )
    reviewed_total = serializers.DecimalField(
        max_digits=18, decimal_places=2, required=False
    )
    order = serializers.IntegerField(min_value=1)
    due_date = serializers.DateField()


class LineSerializer(serializers.ModelSerializer):
    document = serializers.SerializerMethodField()

    def get_document(self, obj) -> str:
        return (
            obj.shipment_line.shipment.number
            if obj.shipment_line_id
            else obj.receipt_line.receipt.number
        )

    class Meta:
        model = InvoiceLine
        fields = (
            "document",
            "sku",
            "quantity",
            "unit_price",
            "discount",
            "tax",
            "shipment_line",
            "receipt_line",
        )


class InvoiceSerializer(serializers.ModelSerializer):
    lines = LineSerializer(many=True, read_only=True)
    outstanding = serializers.DecimalField(
        max_digits=18, decimal_places=2, read_only=True
    )
    status = serializers.SerializerMethodField()

    def get_status(self, obj) -> str:
        if obj.reversed:
            return "reversed"
        amount = obj.outstanding
        if amount < 0:
            return "credit due"
        if amount == 0:
            return "paid"
        return "partial" if amount < obj.total else "issued"

    class Meta:
        model = Invoice
        fields = (
            "id",
            "number",
            "sale",
            "purchase",
            "supplier_reference",
            "party",
            "address",
            "created_at",
            "due_date",
            "total",
            "discount_rate",
            "discount",
            "tax_rate",
            "tax_label",
            "tax",
            "debited",
            "outstanding",
            "status",
            "lines",
        )


class FinanceView(CommandViewSet):
    allowed_roles = write_roles = ("accountant",)


class Match(serializers.Serializer):
    bank_reference = serializers.CharField(max_length=120)
    cleared_on = serializers.DateField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)


class Reversible(FinanceView):
    @command(Reason)
    @action(detail=True, methods=["post"])
    def reverse(self, request, company_id, pk):
        def apply(reason):
            return reverse(
                self.get_queryset().select_for_update().get(pk=self.get_object().pk),
                request.user,
                reason,
            )

        return self.run(Reason, apply)


class InvoiceView(Reversible):
    queryset = Invoice.objects.filter(sale__isnull=False).prefetch_related(
        "lines__shipment_line__shipment",
        "lines__receipt_line__receipt",
        "allocations__payment",
        "credits",
    )
    serializer_class = InvoiceSerializer
    search_fields = ("number", "party")
    purchase = False

    @command(Issue, True)
    def create(self, request, company_id):
        return self.run(
            Issue,
            lambda **data: issue(
                company_id, request.user, purchase=self.purchase, **data
            ),
        )

    @extend_schema(responses={(200, "application/pdf"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"])
    def pdf(self, request, **kwargs):
        return invoice_pdf(self.get_object())

    @extend_schema(responses={(200, "message/rfc822"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"])
    def reminder(self, request, **kwargs):
        from .handoff import reminder

        return reminder(self.get_object())

    @extend_schema(responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["get"])
    def collection(self, request, **kwargs):
        from .handoff import payment_request

        return payment_request(self.get_object())


class BillView(InvoiceView):
    queryset = Invoice.objects.filter(purchase__isnull=False).prefetch_related(
        "lines__shipment_line__shipment",
        "lines__receipt_line__receipt",
        "allocations__payment",
        "credits",
    )
    purchase = True


class AllocationSerializer(serializers.ModelSerializer):
    number = serializers.CharField(source="invoice.number", read_only=True)
    invoice = serializers.IntegerField(min_value=1, source="invoice_id")
    amount = serializers.DecimalField(
        max_digits=18, decimal_places=2, min_value=Decimal("0.01")
    )

    class Meta:
        model = Allocation
        fields = ("number", "invoice", "amount")


class PaymentInput(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=18, decimal_places=2, min_value=Decimal("0.01")
    )
    reference = serializers.CharField(max_length=100)
    allocations = AllocationSerializer(many=True, allow_empty=False)


class PaymentSerializer(serializers.ModelSerializer):
    allocations = AllocationSerializer(many=True)

    class Meta:
        model = Payment
        fields = (
            "id",
            "number",
            "amount",
            "reference",
            "outgoing",
            "is_refund",
            "bank_reference",
            "cleared_on",
            "customer",
            "reversed",
            "allocations",
        )


class PaymentView(Reversible):
    @extend_schema(request=Statement, responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["post"])
    def statement(self, request, company_id):
        data = Statement(data=request.data)
        data.is_valid(raise_exception=True)
        return Response(
            compare(
                company_id,
                data.validated_data["csv"],
                data.validated_data["confirm"],
                Match,
            )
        )

    @command(Match)
    @action(detail=True, methods=["post"])
    def reconcile(self, request, company_id, pk):
        def apply(bank_reference, cleared_on, amount):
            from apps.common.commands import locked

            row = locked(Payment, company_id, pk)
            require(
                not row.reversed
                and not row.bank_reference
                and amount == row.amount
                and row.created_at.astimezone(ZoneInfo("Asia/Kolkata")).date()
                <= cleared_on
                <= today(),
                "Check bank amount, date or existing match.",
            )
            from django.db import IntegrityError, transaction

            from apps.common.services import Conflict

            row.bank_reference = bank_reference.upper()
            require(len(row.bank_reference) <= 120, "Invalid bank reference.")
            row.cleared_on = cleared_on
            try:
                with transaction.atomic():
                    row.save()
            except IntegrityError as exc:
                raise Conflict("Bank reference already matched.") from exc
            return row

        return self.run(Match, apply)

    @command(Reason)
    @action(detail=True, methods=["post"])
    def unmatch(self, request, company_id, pk):
        def apply(reason):
            from apps.common.commands import locked

            row = locked(Payment, company_id, pk)
            require(row.bank_reference, "Not reconciled.")
            row.bank_reference = row.cleared_on = None
            row.save()
            return row

        return self.run(Reason, apply)

    queryset = Payment.objects.prefetch_related("allocations__invoice")
    serializer_class = PaymentSerializer
    search_fields = ("number", "reference", "allocations__invoice__number")

    @command(PaymentInput, True)
    def create(self, request, company_id):
        def apply(allocations, **data):
            rows = [
                {"invoice": row["invoice_id"], "amount": row["amount"]}
                for row in allocations
            ]
            return pay(company_id, request.user, allocations=rows, **data)

        return self.run(PaymentInput, apply)


class RefundInput(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=18, decimal_places=2, min_value=Decimal("0.01")
    )
    invoice = serializers.IntegerField(min_value=1)
    reference = serializers.CharField(max_length=100)


class RefundView(Reversible):
    queryset = Payment.objects.filter(is_refund=True).prefetch_related(
        "allocations__invoice"
    )
    serializer_class = PaymentSerializer
    search_fields = ("number", "reference", "allocations__invoice__number")

    @command(RefundInput, True)
    def create(self, request, company_id):
        return self.run(
            RefundInput, lambda **data: refund(company_id, request.user, **data)
        )


class CreditInput(serializers.Serializer):
    returned = serializers.IntegerField(min_value=1)


class CreditSerializer(serializers.ModelSerializer):
    class Meta:
        model = CreditNote
        fields = ("id", "number", "invoice", "returned", "amount")


class CreditView(FinanceView):
    queryset = CreditNote.objects.all()
    serializer_class = CreditSerializer
    search_fields = ("number", "invoice__number")

    @command(CreditInput, True)
    def create(self, request, company_id):
        return self.run(
            CreditInput,
            lambda returned: issue_credit(company_id, request.user, returned),
        )


class JournalSerializer(serializers.ModelSerializer):
    class Meta:
        model = Journal
        fields = (
            "id",
            "number",
            "posting_date",
            "source",
            "debit",
            "credit",
            "amount",
            "reversal_of",
            "reason",
        )


class LockInput(serializers.Serializer):
    through = serializers.DateField()


class JournalView(FinanceView):
    queryset = Journal.objects.all()
    serializer_class = JournalSerializer
    search_fields = ("number", "source", "debit", "credit")

    @command(LockInput)
    @action(detail=False, methods=["post"])
    def close(self, request, company_id):
        def apply(through):
            require(through <= today(), "Cannot lock a future period.")
            lock_sequence(company_id, "JE")
            return PeriodLock.objects.create(
                company_id=company_id, through=through, actor=request.user
            )

        return self.run(LockInput, apply)

    @extend_schema(responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["get"])
    def dashboard(self, request, company_id):
        from .reports import breakdown

        if "metric" in request.query_params:
            return Response(
                {"results": list(breakdown(company_id, request.query_params["metric"]))}
            )
        return Response(overview(company_id))

    @extend_schema(responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["get"])
    def aging(self, request, company_id):
        return Response({"results": list(aging(company_id))})
