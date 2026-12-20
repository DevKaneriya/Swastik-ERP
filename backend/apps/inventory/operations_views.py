from rest_framework import serializers as s
from rest_framework.decorators import action

from apps.common.commands import CommandViewSet, command

from . import operations as ops
from .models import Lot, Pick, StockCount, StockReturn, Transfer


class WarehouseView(CommandViewSet):
    allowed_roles = ("warehouse", "accountant")
    write_roles = ("warehouse",)


class LotSerializer(s.ModelSerializer):
    sku = s.CharField(source="balance.variant.sku")
    warehouse = s.CharField(source="balance.warehouse.name")
    receipt = s.CharField(source="origin.receipt.number")

    class Meta:
        model = Lot
        fields = (
            "id",
            "sku",
            "warehouse",
            "batch",
            "receipt",
            "expires",
            "quantity",
            "held",
        )


class Hold(s.Serializer):
    held = s.IntegerField(min_value=0)


class LotView(WarehouseView):
    queryset = Lot.objects.select_related(
        "balance__warehouse", "balance__variant", "origin__receipt"
    )
    serializer_class = LotSerializer
    search_fields = (
        "balance__variant__sku",
        "balance__variant__barcode",
        "batch",
        "origin__receipt__number",
    )

    @command(Hold)
    @action(detail=True, methods=["post"])
    def hold(self, request, company_id, pk):
        return self.run(Hold, lambda held: ops.hold(company_id, pk, held))


class PickSerializer(s.ModelSerializer):
    shipment = s.CharField(source="shipment_line.shipment.number")
    receipt = s.CharField(source="lot.origin.receipt.number")
    batch = s.CharField(source="lot.batch")
    sku = s.CharField(source="lot.balance.variant.sku")

    class Meta:
        model = Pick
        fields = ("id", "shipment", "sku", "batch", "receipt", "quantity", "returned")


class PickView(WarehouseView):
    queryset = Pick.objects.select_related(
        "shipment_line__shipment", "lot__origin__receipt", "lot__balance__variant"
    )
    serializer_class = PickSerializer
    search_fields = (
        "shipment_line__shipment__number",
        "lot__batch",
        "lot__balance__variant__sku",
    )


class TransferInput(s.Serializer):
    lot = s.IntegerField(min_value=1)
    destination = s.IntegerField(min_value=1)
    quantity = s.IntegerField(min_value=1, max_value=10**15 - 1)


class TransferSerializer(s.ModelSerializer):
    target = s.CharField(source="destination.name")
    batch = s.CharField(source="lot.batch")
    source = s.CharField(source="lot.balance.warehouse.name")

    class Meta:
        model = Transfer
        fields = (
            "id",
            "number",
            "lot",
            "batch",
            "source",
            "target",
            "quantity",
            "status",
        )


class TransferReceipt(s.Serializer):
    counted = s.IntegerField(min_value=0)


class TransferView(WarehouseView):
    queryset = Transfer.objects.select_related("lot__balance__warehouse", "destination")
    serializer_class = TransferSerializer
    search_fields = ("number", "lot__batch")

    def roles_for_action(self):
        return () if self.action == "approve" else super().roles_for_action()

    @command(TransferInput, True)
    def create(self, request, company_id):
        return self.run(
            TransferInput, lambda **data: ops.create_transfer(company_id, **data)
        )

    @command()
    @action(detail=True, methods=["post"])
    def approve(self, request, company_id, pk):
        return self.run(
            None, lambda: ops.transfer(company_id, request.user, pk, self.action)
        )

    @command()
    @action(detail=True, methods=["post"])
    def send(self, request, company_id, pk):
        return self.run(
            None, lambda: ops.transfer(company_id, request.user, pk, self.action)
        )

    @command(TransferReceipt)
    @action(detail=True, methods=["post"])
    def receive(self, request, company_id, pk):
        return self.run(
            TransferReceipt,
            lambda counted: ops.transfer(
                company_id, request.user, pk, self.action, counted
            ),
        )

    @command()
    @action(detail=True, methods=["post"])
    def cancel(self, request, company_id, pk):
        return self.run(
            None, lambda: ops.transfer(company_id, request.user, pk, self.action)
        )


class ReturnInput(s.Serializer):
    pick = s.IntegerField(min_value=1)
    quantity = s.IntegerField(min_value=1)
    quarantine = s.IntegerField(min_value=0, default=0)
    reason = s.CharField(max_length=300)


class ReturnSerializer(s.ModelSerializer):
    batch = s.CharField(source="pick.lot.batch")
    receipt = s.CharField(source="pick.lot.origin.receipt.number")
    shipment = s.CharField(source="pick.shipment_line.shipment.number")

    class Meta:
        model = StockReturn
        fields = (
            "id",
            "number",
            "batch",
            "receipt",
            "shipment",
            "quantity",
            "quarantine",
            "reason",
        )


class ReturnView(WarehouseView):
    queryset = StockReturn.objects.select_related(
        "pick__lot__origin__receipt", "pick__shipment_line__shipment"
    )
    serializer_class = ReturnSerializer
    search_fields = ("number", "pick__lot__batch")

    @command(ReturnInput, True)
    def create(self, request, company_id):
        return self.run(
            ReturnInput,
            lambda **data: ops.stock_return(company_id, request.user, **data),
        )


class CountInput(s.Serializer):
    lot = s.IntegerField(min_value=1)
    expected = s.IntegerField(min_value=0, max_value=10**15 - 1)
    counted = s.IntegerField(min_value=0, max_value=10**15 - 1)
    reason = s.CharField(max_length=300)


class CountSerializer(s.ModelSerializer):
    class Meta:
        model = StockCount
        fields = ("id", "lot", "expected", "counted", "reason", "created_at")


class CountView(WarehouseView):
    queryset = StockCount.objects.all()
    serializer_class = CountSerializer
    write_roles = ()
    search_fields = ("lot__batch", "reason")

    @command(CountInput, True)
    def create(self, request, company_id):
        return self.run(
            CountInput, lambda **data: ops.reconcile(company_id, request.user, **data)
        )
