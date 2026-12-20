from rest_framework import serializers

from apps.common.views import CompanyViewSet

from .models import StockBalance, StockMovement


class BalanceSerializer(serializers.ModelSerializer):
    low_stock = serializers.IntegerField(source="variant.low_stock")
    sku = serializers.CharField(source="variant.sku")
    location = serializers.CharField(source="warehouse.name")
    unavailable = serializers.IntegerField(read_only=True)
    available = serializers.DecimalField(
        max_digits=18, decimal_places=3, read_only=True
    )

    class Meta:
        model = StockBalance
        fields = (
            "id",
            "warehouse",
            "location",
            "variant",
            "sku",
            "on_hand",
            "reserved",
            "unavailable",
            "available",
            "average_cost",
            "low_stock",
        )

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if self.context["role"] not in ("owner", "accountant"):
            data.pop("average_cost")
        return data


class BalanceViewSet(CompanyViewSet):
    queryset = StockBalance.objects.select_related(
        "warehouse", "variant"
    ).prefetch_related("lots")
    serializer_class = BalanceSerializer
    allowed_roles = ("sales", "warehouse", "accountant")
    search_fields = ("variant__sku", "variant__barcode", "warehouse__name")

    def get_queryset(self):
        rows = super().get_queryset()
        for field in ("warehouse", "variant"):
            value = self.request.query_params.get(field)
            if value:
                if not value.isdecimal() or len(value) > 18:
                    return rows.none()
                rows = rows.filter(**{field: value})
        return rows


class MovementSerializer(serializers.ModelSerializer):
    sku = serializers.CharField(source="balance.variant.sku")
    location = serializers.CharField(source="balance.warehouse.name")
    document = serializers.SerializerMethodField()

    class Meta:
        model = StockMovement
        fields = (
            "id",
            "balance",
            "sku",
            "location",
            "quantity",
            "unit_cost",
            "receipt_line",
            "shipment_line",
            "document",
            "occurred_at",
        )

    def get_document(self, obj) -> str:
        if obj.transfer_id:
            return obj.transfer.number
        if obj.returned_id:
            return obj.returned.number
        if obj.supplier_return_id:
            return obj.supplier_return.number
        if obj.count_id:
            return f"Count {obj.count_id}"
        return (
            obj.receipt_line.receipt.number
            if obj.receipt_line_id
            else obj.shipment_line.shipment.number
        )

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if self.context["role"] == "warehouse":
            data.pop("unit_cost")
        return data


class MovementViewSet(CompanyViewSet):
    queryset = StockMovement.objects.select_related(
        "transfer",
        "returned",
        "supplier_return",
        "balance__variant",
        "balance__warehouse",
        "receipt_line__receipt",
        "shipment_line__shipment",
    )
    serializer_class = MovementSerializer
    allowed_roles = ("warehouse", "accountant")
    search_fields = (
        "balance__variant__sku",
        "balance__variant__barcode",
        "transfer__number",
        "returned__number",
        "supplier_return__number",
        "receipt_line__receipt__number",
        "shipment_line__shipment__number",
    )
