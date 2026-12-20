from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.purchasing.models import PurchaseOrder, Receipt, ReceiptLine
from apps.purchasing.services import process_purchase
from apps.sales.models import SalesOrder, Shipment, ShipmentLine
from apps.sales.services import deliver, process_sale

from .orders import (
    Posting,
    PurchaseSerializer,
    Reason,
    ReceiptPosting,
    SalesSerializer,
    save_draft,
)
from .services import execute_once
from .views import CompanyViewSet


class Outcome(serializers.Serializer):
    id = serializers.IntegerField()
    status = serializers.CharField()
    document = serializers.CharField(required=False)


def operation(body):
    return extend_schema(
        request=body,
        responses={200: Outcome},
        parameters=[
            OpenApiParameter(
                "Idempotency-Key", str, OpenApiParameter.HEADER, required=True
            )
        ],
    )


class OrderViewSet(CompanyViewSet):
    search_fields = ("number", "lines__variant__sku")
    ordering_fields = ("number", "created_at", "id")
    purchase = False

    def get_queryset(self):
        rows = super().get_queryset()
        status = self.request.query_params.get("status")
        return rows.filter(status=status) if status and self.action == "list" else rows

    def write(self, request, pk=None) -> Response:
        form = self.get_serializer(data=request.data, partial=pk is not None)
        form.is_valid(raise_exception=True)
        order = save_draft(
            self.kwargs["company_id"],
            request.user,
            form.validated_data,
            self.purchase,
            pk,
        )
        return Response(self.get_serializer(order).data, status=200 if pk else 201)

    def create(self, request, **kwargs) -> Response:
        if request.headers.get("Idempotency-Key"):
            result = execute_once(
                request,
                kwargs["company_id"],
                f"{self.basename}.create",
                lambda: self.write(request).data,
            )
            return Response(result, status=201)
        return self.write(request)

    def partial_update(self, request, **kwargs) -> Response:
        return self.write(request, kwargs["pk"])

    def transition(self, request) -> Response:
        company = self.kwargs["company_id"]
        service = process_purchase if self.purchase else process_sale
        return Response(
            execute_once(
                request,
                company,
                f"{self.basename}.{self.action}",
                lambda: service(
                    company, self.kwargs["pk"], self.action, request.user, request.data
                ),
            )
        )


class PurchaseViewSet(OrderViewSet):
    purchase = True
    queryset = PurchaseOrder.objects.select_related(
        "supplier", "warehouse"
    ).prefetch_related("lines__variant")
    serializer_class = PurchaseSerializer
    allowed_roles = ("warehouse", "accountant")

    def roles_for_action(self) -> tuple:
        if self.action == "receive":
            return ("warehouse",)
        return super().roles_for_action()

    @operation(None)
    @action(detail=True, methods=["post"])
    def approve(self, request, **kwargs) -> Response:
        return self.transition(request)

    @operation(Reason)
    @action(detail=True, methods=["post"])
    def reject(self, request, **kwargs) -> Response:
        return self.transition(request)

    @operation(None)
    @action(detail=True, methods=["post"])
    def cancel(self, request, **kwargs) -> Response:
        return self.transition(request)

    @operation(Reason)
    @action(detail=True, methods=["post"])
    def close(self, request, **kwargs) -> Response:
        return self.transition(request)

    @operation(ReceiptPosting)
    @action(detail=True, methods=["post"])
    def receive(self, request, **kwargs) -> Response:
        return self.transition(request)


class SalesViewSet(OrderViewSet):
    queryset = SalesOrder.objects.select_related(
        "customer", "warehouse"
    ).prefetch_related("lines__variant", "lines__reservation")
    serializer_class = SalesSerializer
    allowed_roles = ("warehouse", "accountant", "sales")

    def roles_for_action(self) -> tuple:
        if self.action == "dispatch_stock":
            return ("warehouse",)
        if self.action in (
            "create",
            "partial_update",
            "confirm",
            "cancel",
            "backorder",
        ):
            return ("sales",)
        return super().roles_for_action()

    @operation(Reason)
    @action(detail=True, methods=["post"])
    def override(self, request, **kwargs):
        return self.transition(request)

    @operation(None)
    @action(detail=True, methods=["post"])
    def backorder(self, request, **kwargs):
        return self.transition(request)

    @operation(None)
    @action(detail=True, methods=["post"])
    def confirm(self, request, **kwargs) -> Response:
        return self.transition(request)

    @operation(None)
    @action(detail=True, methods=["post"])
    def cancel(self, request, **kwargs) -> Response:
        return self.transition(request)

    @operation(Posting)
    @action(detail=True, methods=["post"], url_path="dispatch")
    def dispatch_stock(self, request, **kwargs) -> Response:
        return self.transition(request)


class ReceiptLineSerializer(serializers.ModelSerializer):
    sku = serializers.CharField(source="order_line.variant.sku", read_only=True)

    class Meta:
        model = ReceiptLine
        fields = ("id", "order_line", "sku", "quantity")


class ReceiptSerializer(serializers.ModelSerializer):
    order_number = serializers.CharField(source="order.number", read_only=True)
    lines = ReceiptLineSerializer(many=True, read_only=True)

    class Meta:
        model = Receipt
        fields = ("id", "order", "order_number", "number", "posted_at", "lines")


class ReceiptViewSet(CompanyViewSet):
    queryset = Receipt.objects.select_related("order").prefetch_related(
        "lines__order_line__variant"
    )
    serializer_class = ReceiptSerializer
    allowed_roles = ("warehouse", "accountant")
    search_fields = ("number", "order__number")


class ShipmentLineSerializer(serializers.ModelSerializer):
    sku = serializers.CharField(source="order_line.variant.sku", read_only=True)

    class Meta:
        model = ShipmentLine
        fields = ("id", "order_line", "sku", "quantity")


class ShipmentSerializer(serializers.ModelSerializer):
    order_number = serializers.CharField(source="order.number", read_only=True)
    lines = ShipmentLineSerializer(many=True, read_only=True)

    class Meta:
        model = Shipment
        fields = (
            "id",
            "order",
            "order_number",
            "number",
            "posted_at",
            "delivered_at",
            "carrier_reference",
            "proof",
            "failure",
            "lines",
        )


class Delivery(serializers.Serializer):
    carrier_reference = serializers.CharField(
        max_length=100, required=False, allow_blank=True
    )
    proof = serializers.CharField(max_length=300, required=False, allow_blank=True)


class ShipmentViewSet(CompanyViewSet):
    queryset = Shipment.objects.select_related("order").prefetch_related(
        "lines__order_line__variant"
    )
    serializer_class = ShipmentSerializer
    allowed_roles = ("warehouse", "sales", "accountant")
    search_fields = ("number", "order__number")

    def roles_for_action(self) -> tuple:
        if self.action in ("deliver", "failed", "manifest"):
            return ("warehouse",)
        return super().roles_for_action()

    def record(self, request, company_id, pk, form):
        data = form(data=request.data)
        data.is_valid(raise_exception=True)
        return Response(
            execute_once(
                request,
                company_id,
                "shipment." + self.action,
                lambda: deliver(company_id, pk, **data.validated_data),
            )
        )

    @extend_schema(responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["get"])
    def manifest(self, request, **kwargs):
        row = self.get_object()
        return Response(
            {
                "reference": row.number,
                "carrier_reference": row.carrier_reference,
                "recipient": row.order.customer.name,
                "address": row.order.address,
                "order": row.order.number,
                "items": [
                    {"sku": line.order_line.variant.sku, "units": int(line.quantity)}
                    for line in row.lines.all()
                ],
            },
            headers={"Cache-Control": "private, no-store"},
        )

    @operation(Delivery)
    @action(detail=True, methods=["post"])
    def deliver(self, request, company_id, pk):
        return self.record(request, company_id, pk, Delivery)

    @operation(Reason)
    @action(detail=True, methods=["post"])
    def failed(self, request, company_id, pk):
        return self.record(request, company_id, pk, Reason)
