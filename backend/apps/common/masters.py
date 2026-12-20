from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import mixins, serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.catalog.imports import ImportInput, import_products
from apps.catalog.models import Product, Unit, Variant
from apps.inventory.models import Warehouse
from apps.organizations.models import Branch
from apps.partners.models import Customer, Supplier

from .views import CompanyViewSet, MasterViewSet


class CompanyReference(serializers.PrimaryKeyRelatedField):
    def get_queryset(self):
        rows = super().get_queryset().filter(company_id=self.context.get("company_id"))
        if rows.model is Branch:
            return rows
        if rows.model is Variant:
            rows = rows.filter(product__active=True, unit__active=True)
        return rows.filter(active=True)


class BranchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Branch
        fields = ("id", "name")


class BranchViewSet(mixins.CreateModelMixin, CompanyViewSet):
    def perform_create(self, serializer):
        from .commands import require

        require(
            not self.get_queryset()
            .filter(name=serializer.validated_data["name"])
            .exists(),
            "Branch already exists.",
        )
        serializer.save(company_id=self.kwargs["company_id"])

    queryset = Branch.objects.all()
    serializer_class = BranchSerializer
    allowed_roles = ("warehouse", "sales", "accountant", "manager", "hr", "employee")
    search_fields = ("name",)


class UnitSerializer(serializers.ModelSerializer):
    class Meta:
        model = Unit
        fields = ("id", "name", "active")
        read_only_fields = ("active",)


class UnitViewSet(MasterViewSet):
    queryset = Unit.objects.all()
    serializer_class = UnitSerializer


class SkuField(serializers.CharField):
    def to_internal_value(self, data):
        return super().to_internal_value(data).upper()


class ProductSerializer(serializers.ModelSerializer):
    sku = SkuField(max_length=80, write_only=True)
    unit = CompanyReference(queryset=Unit.objects.all(), write_only=True)
    variants = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    skus = serializers.SlugRelatedField(
        source="variants", slug_field="sku", many=True, read_only=True
    )

    class Meta:
        model = Product
        fields = (
            "id",
            "name",
            "active",
            "sku",
            "unit",
            "variants",
            "skus",
            "category",
            "brand",
        )
        read_only_fields = ("active",)

    def create(self, validated_data: dict) -> Product:
        sku = validated_data.pop("sku")
        unit = validated_data.pop("unit")
        product = Product.objects.create(**validated_data)
        Variant.objects.create(
            company=product.company, product=product, sku=sku, unit=unit
        )
        return product

    def validate(self, attrs: dict) -> dict:
        if self.instance and {"sku", "unit"} & attrs.keys():
            raise serializers.ValidationError("Edit the variant separately.")
        return attrs


class ProductViewSet(MasterViewSet):
    queryset = Product.objects.prefetch_related("variants")
    serializer_class = ProductSerializer
    search_fields = ("name", "variants__sku", "category", "brand")

    @extend_schema(request=ImportInput, responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["post"], url_path="import")
    def bulk_import(self, request, company_id):
        form = ImportInput(data=request.data)
        form.is_valid(raise_exception=True)
        return Response(
            import_products(
                company_id, form.validated_data["csv"], form.validated_data["confirm"]
            )
        )


class VariantSerializer(serializers.ModelSerializer):
    sku = SkuField(max_length=80)
    product = CompanyReference(queryset=Product.objects.all())
    unit = CompanyReference(queryset=Unit.objects.all())
    name = serializers.CharField(source="product.name", read_only=True)

    class Meta:
        model = Variant
        fields = (
            "id",
            "product",
            "name",
            "sku",
            "barcode",
            "unit",
            "active",
            "low_stock",
        )
        read_only_fields = ("active",)

    def validate(self, attrs: dict) -> dict:
        if self.instance and any(
            attrs.get(field, getattr(self.instance, field))
            != getattr(self.instance, field)
            for field in ("product", "unit")
        ):
            raise serializers.ValidationError(
                "Create a new variant to change its product or unit."
            )
        return attrs


class VariantViewSet(MasterViewSet):
    def roles_for_action(self):
        return (
            self.allowed_roles if self.action == "label" else super().roles_for_action()
        )

    @extend_schema(responses={(200, "application/pdf"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"])
    def label(self, request, **kwargs):
        from apps.catalog.extras import label

        return label(self.get_object())

    queryset = Variant.objects.select_related("product", "unit")
    serializer_class = VariantSerializer
    search_fields = ("sku", "barcode", "product__name")
    ordering_fields = ("id", "sku")
    ordering = ("sku",)

    def get_queryset(self):
        rows = super().get_queryset()
        if self.request.query_params.get("active") == "true":
            return rows.filter(product__active=True, unit__active=True)
        return rows


class WarehouseSerializer(serializers.ModelSerializer):
    branch = CompanyReference(queryset=Branch.objects.all())

    class Meta:
        model = Warehouse
        fields = ("id", "name", "branch", "active")
        read_only_fields = ("active",)

    def validate_branch(self, value: Branch) -> Branch:
        if self.instance and self.instance.branch_id != value.pk:
            raise serializers.ValidationError(
                "Cannot move a warehouse between branches."
            )
        return value


class WarehouseViewSet(MasterViewSet):
    queryset = Warehouse.objects.all()
    serializer_class = WarehouseSerializer


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ("id", "name", "address", "email", "phone", "terms_days", "active")
        read_only_fields = ("active",)


class SupplierViewSet(MasterViewSet):
    queryset = Supplier.objects.all()
    serializer_class = SupplierSerializer
    allowed_roles = ("accountant",)


class CustomerSerializer(serializers.ModelSerializer):
    def validate_credit_limit(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError("Credit limit cannot be negative.")
        if self.context["role"] != "owner":
            raise serializers.ValidationError("Only owners set credit limits.")
        return value

    class Meta:
        model = Customer
        fields = (
            "id",
            "name",
            "address",
            "email",
            "phone",
            "terms_days",
            "active",
            "credit_limit",
        )

        read_only_fields = ("active",)


class CustomerViewSet(MasterViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer
    allowed_roles = ("sales", "accountant")

    def roles_for_action(self) -> tuple:
        return (
            ("sales",)
            if self.action in ("create", "partial_update")
            else super().roles_for_action()
        )
