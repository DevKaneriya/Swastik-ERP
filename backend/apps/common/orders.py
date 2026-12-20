from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers

from apps.catalog.models import Variant
from apps.inventory.models import Warehouse
from apps.partners.models import Customer, Supplier
from apps.purchasing.models import PurchaseOrder, PurchaseOrderLine
from apps.sales.models import SalesOrder, SalesOrderLine

from .masters import CompanyReference
from .services import Conflict, next_number


class WholeQuantity(serializers.DecimalField):
    def __init__(self, **kwargs):
        super().__init__(max_digits=18, decimal_places=3, min_value=1, **kwargs)

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        if value != value.to_integral_value():
            self.fail("invalid")
        return value


class OrderLineSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    variant = CompanyReference(queryset=Variant.objects.all())
    sku = serializers.CharField(source="variant.sku", read_only=True)
    quantity = WholeQuantity()
    unit_price = serializers.DecimalField(
        max_digits=18, decimal_places=2, min_value=0, max_value=99999999999999
    )

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if self.context.get("role") == "warehouse":
            data.pop("unit_price", None)
        return data


class PurchaseLineSerializer(OrderLineSerializer):
    received = serializers.DecimalField(max_digits=18, decimal_places=3, read_only=True)


class SalesLineSerializer(OrderLineSerializer):
    dispatched = serializers.DecimalField(
        max_digits=18, decimal_places=3, read_only=True
    )
    reserved = serializers.DecimalField(
        source="reservation.remaining",
        max_digits=18,
        decimal_places=3,
        read_only=True,
        default="0.000",
    )


class OrderSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    number = serializers.CharField(read_only=True)
    location = serializers.CharField(source="warehouse.name", read_only=True)
    warehouse = CompanyReference(queryset=Warehouse.objects.all())
    status = serializers.CharField(read_only=True)
    address = serializers.CharField(read_only=True)
    reason = serializers.CharField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)

    def validate_lines(self, lines: list) -> list:
        if any(
            not {"variant", "quantity", "unit_price"} <= row.keys() for row in lines
        ):
            raise serializers.ValidationError("Supply complete replacement lines.")
        if len({line["variant"].pk for line in lines}) != len(lines):
            raise serializers.ValidationError("Combine repeated SKUs into one line.")
        return lines


class PurchaseSerializer(OrderSerializer):
    party = serializers.CharField(source="supplier.name", read_only=True)
    supplier = CompanyReference(queryset=Supplier.objects.all())
    lines = PurchaseLineSerializer(many=True, allow_empty=False)
    promised_date = serializers.DateField(required=False, allow_null=True)


class SalesSerializer(OrderSerializer):
    party = serializers.CharField(source="customer.name", read_only=True)
    customer = CompanyReference(queryset=Customer.objects.all())
    lines = SalesLineSerializer(many=True, allow_empty=False)


class PostingLine(serializers.Serializer):
    order_line = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    quantity = WholeQuantity()


class ReceiptPostingLine(PostingLine):
    batch = serializers.CharField(max_length=80, required=False, allow_blank=True)
    expires = serializers.DateField(required=False, allow_null=True)
    held = serializers.IntegerField(min_value=0, default=0)


class Posting(serializers.Serializer):
    lines = PostingLine(many=True, allow_empty=False)

    def validate_lines(self, lines: list) -> list:
        if len({line["order_line"] for line in lines}) != len(lines):
            raise serializers.ValidationError("An order line may only appear once.")
        return lines


class ReceiptPosting(Posting):
    lines = ReceiptPostingLine(many=True, allow_empty=False)


class Reason(serializers.Serializer):
    reason = serializers.CharField(max_length=300)


@transaction.atomic
def save_draft(company_id: int, actor, data: dict, purchase: bool, pk=None):
    model, line_model, party, kind = (
        (PurchaseOrder, PurchaseOrderLine, "supplier", "PO")
        if purchase
        else (SalesOrder, SalesOrderLine, "customer", "SO")
    )
    lines = data.pop("lines", None)
    if party in data:
        data["address"] = data[party].address
    if pk is not None:
        order = get_object_or_404(
            model.objects.select_for_update(), company_id=company_id, pk=pk
        )
        if order.status != "draft":
            raise Conflict("Only drafts can be edited.")
        for key, value in data.items():
            setattr(order, key, value)
        order.save()
        if lines is not None:
            order.lines.all().delete()
    else:
        order = model.objects.create(
            company_id=company_id,
            created_by=actor,
            number=next_number(company_id, kind),
            **data,
        )
    if lines is not None:
        line_model.objects.bulk_create(
            [line_model(company_id=company_id, order=order, **row) for row in lines]
        )
    return order


def checked_lines(order, party: str) -> list:
    lines = list(
        order.lines.select_related("variant__unit", "variant__product").order_by(
            "variant_id"
        )
    )
    if (
        not getattr(order, party).active
        or not order.warehouse.active
        or any(
            not (
                line.variant.active
                and line.variant.unit.active
                and line.variant.product.active
            )
            for line in lines
        )
    ):
        raise Conflict("Replace archived references before proceeding.")
    return lines


def posting_lines(order, data: dict) -> list:
    form = (ReceiptPosting if isinstance(order, PurchaseOrder) else Posting)(data=data)
    form.is_valid(raise_exception=True)
    amounts = {row["order_line"]: row for row in form.validated_data["lines"]}
    lines = list(order.lines.filter(pk__in=amounts).order_by("variant_id"))
    if len(lines) != len(amounts):
        raise serializers.ValidationError("Line does not belong to this order.")
    return [(line, amounts[line.pk]) for line in lines]
