from datetime import timedelta
from decimal import Decimal

from django.shortcuts import get_object_or_404
from rest_framework import serializers as s
from rest_framework.decorators import action

from apps.catalog.models import Variant
from apps.common.commands import CommandViewSet, command, locked, require
from apps.common.orders import PurchaseSerializer, save_draft
from apps.finance.services import today
from apps.inventory.models import Warehouse
from apps.partners.models import Supplier

from .models import Offer, QuoteRequest


class RequestForm(s.Serializer):
    variant = s.IntegerField(min_value=1)
    warehouse = s.IntegerField(min_value=1)
    quantity = s.IntegerField(min_value=1, max_value=999999999)
    deadline = s.DateField()


class RequestRow(s.ModelSerializer):
    sku = s.CharField(source="variant.sku")
    comparison = s.SerializerMethodField()

    def get_comparison(self, obj) -> str:
        return "; ".join(
            f"{o.supplier.name}: INR {o.price * obj.quantity}, {o.lead_days} days"
            for o in sorted(obj.offers.all(), key=lambda o: (o.price, o.lead_days))
        )

    class Meta:
        model = QuoteRequest
        fields = (
            "id",
            "sku",
            "warehouse",
            "quantity",
            "deadline",
            "comparison",
            "order",
        )


class Requests(CommandViewSet):
    allowed_roles = ("accountant",)
    queryset = QuoteRequest.objects.select_related("variant").prefetch_related(
        "offers__supplier"
    )
    serializer_class = RequestRow
    search_fields = ("variant__sku", "warehouse__name")

    @command(RequestForm, True)
    def create(self, request, company_id):
        def apply(variant, warehouse, deadline, quantity):
            require(deadline >= today(), "Deadline has passed.")
            item = get_object_or_404(
                Variant,
                company_id=company_id,
                pk=variant,
                active=True,
                product__active=True,
                unit__active=True,
            )
            location = get_object_or_404(
                Warehouse, company_id=company_id, pk=warehouse, active=True
            )
            return QuoteRequest.objects.create(
                company_id=company_id,
                variant=item,
                warehouse=location,
                deadline=deadline,
                quantity=quantity,
            )

        return self.run(RequestForm, apply)


class OfferForm(s.Serializer):
    request = s.IntegerField(min_value=1)
    supplier = s.IntegerField(min_value=1)
    price = s.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    lead_days = s.IntegerField(min_value=0, max_value=3650)


class OfferRow(s.ModelSerializer):
    party = s.CharField(source="supplier.name")
    sku = s.CharField(source="request.variant.sku")
    order = s.PrimaryKeyRelatedField(source="request.order", read_only=True)

    class Meta:
        model = Offer
        fields = (
            "id",
            "request",
            "party",
            "sku",
            "price",
            "lead_days",
            "chosen",
            "order",
        )


class Offers(CommandViewSet):
    allowed_roles = ("accountant",)
    queryset = Offer.objects.select_related("supplier", "request__variant")
    serializer_class = OfferRow
    search_fields = ("supplier__name", "request__variant__sku")

    @command(OfferForm, True)
    def create(self, request, company_id):
        def apply(request, supplier, **data):
            rfq = locked(QuoteRequest, company_id, request)
            require(not rfq.order_id and rfq.deadline >= today(), "Request closed.")
            party = get_object_or_404(
                Supplier, pk=supplier, company_id=company_id, active=True
            )
            return Offer.objects.create(
                company_id=company_id, request=rfq, supplier=party, **data
            )

        return self.run(OfferForm, apply)

    @command()
    @action(detail=True, methods=["post"])
    def select(self, request, company_id, pk):
        def apply():
            offer = self.get_object()
            row = locked(QuoteRequest, company_id, offer.request_id)
            require(not row.order_id, "A draft was already created.")
            form = PurchaseSerializer(
                data={
                    "supplier": offer.supplier_id,
                    "warehouse": row.warehouse_id,
                    "promised_date": today() + timedelta(days=offer.lead_days),
                    "lines": [
                        {
                            "variant": row.variant_id,
                            "quantity": row.quantity,
                            "unit_price": offer.price,
                        }
                    ],
                },
                context=self.get_serializer_context(),
            )
            form.is_valid(raise_exception=True)
            row.order = save_draft(company_id, request.user, form.validated_data, True)
            row.save()
            offer.chosen = True
            offer.save()
            return row.order

        return self.run(None, apply)
