from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import filters, mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.organizations.models import Membership
from apps.organizations.views import CompanyOrdering, CompanyPagination

from .models import AuditEvent
from .services import Conflict

# Only operations with a physical location carry branch ownership. Contacts
# and the SKU catalogue are shared within a company.
BRANCH_PATHS = {
    "organizations.branch": "id",
    "inventory.warehouse": "branch_id",
    "inventory.stockbalance": "warehouse__branch_id",
    "inventory.stockmovement": "balance__warehouse__branch_id",
    "inventory.lot": "balance__warehouse__branch_id",
    "inventory.pick": "lot__balance__warehouse__branch_id",
    "inventory.transfer": "lot__balance__warehouse__branch_id",
    "inventory.stockcount": "lot__balance__warehouse__branch_id",
    "inventory.stockreturn": "pick__lot__balance__warehouse__branch_id",
    "sales.salesorder": "warehouse__branch_id",
    "sales.shipment": "order__warehouse__branch_id",
    "purchasing.purchaseorder": "warehouse__branch_id",
    "purchasing.receipt": "order__warehouse__branch_id",
    "finance.quote": "warehouse__branch_id",
}


def in_branch(rows, branch):
    name = rows.model._meta.label_lower
    if branch and name in BRANCH_PATHS:
        rows = rows.filter(**{BRANCH_PATHS[name]: branch})
        if name == "inventory.transfer":
            rows = rows.filter(destination__branch_id=branch)
    return rows


class CompanyAccess:
    def dispatch(self, request, *args, **kwargs):
        if request.method not in ("POST", "PATCH", "DELETE", "PUT"):
            return super().dispatch(request, *args, **kwargs)
        with transaction.atomic():
            response = super().dispatch(request, *args, **kwargs)
            if response.status_code >= 400:
                transaction.set_rollback(True)
            elif self.action in ("bulk_import", "statement") and not response.data.get(
                "created"
            ):
                return response
            elif not getattr(self.request, "replayed", False) and self.action not in (
                "ask",
                "draft",
            ):
                data = self.request.data if isinstance(self.request.data, dict) else {}
                private = self.basename in {
                    "employees",
                    "attendance",
                    "leave",
                    "payslips",
                    "documents",
                    "tickets",
                }
                fields = ", ".join(
                    sorted(
                        k
                        for k in data
                        if k
                        in {
                            "name",
                            "role",
                            "active",
                            "branch",
                            "status",
                            "address",
                            "sku",
                            "warehouse",
                            "customer",
                            "supplier",
                            "quantity",
                            "lines",
                            "amount",
                            "allocations",
                            "held",
                            "credit_limit",
                            "hr_access",
                            "due_date",
                            "paid",
                            "reason",
                            "reference",
                            "supplier_reference",
                            "order",
                            "project",
                            "description",
                        }
                    )
                )
                record = (
                    (response.data or {}).get("number")
                    or kwargs.get("pk")
                    or (response.data or {}).get("id", "")
                )
                AuditEvent.objects.create(
                    company_id=kwargs["company_id"],
                    actor=self.request.user,
                    action=f"{self.basename}.{self.action}",
                    record=str(record),
                    request_id=getattr(request, "request_id", ""),
                    fields="" if private else fields,
                    reason=str(data.get("reason", ""))[:300]
                    if self.action
                    in ("reject", "close", "reverse", "override", "unmatch")
                    and not private
                    else "",
                )
            return response

    lookup_value_converter = "int"
    pagination_class = CompanyPagination
    filter_backends = (filters.SearchFilter, CompanyOrdering)
    ordering_fields = ("id",)
    ordering = ("-id",)
    allowed_roles = ()

    def check_permissions(self, request) -> None:
        super().check_permissions(request)
        membership = get_object_or_404(
            Membership,
            user=request.user,
            company_id=self.kwargs["company_id"],
            active=True,
        )
        if membership.branch_id and (
            membership.role not in ("warehouse", "sales")
            or membership.branch.company_id != membership.company_id
        ):
            raise PermissionDenied("Invalid branch grant.")
        self.membership = membership
        self.role = membership.role
        if self.role != "owner" and self.role not in self.roles_for_action():
            raise PermissionDenied("Not permitted for this company role.")
        if membership.branch_id and request.method in ("POST", "PATCH"):
            if (
                self.kwargs.get("pk")
                and hasattr(self, "queryset")
                and self.queryset is not None
                and self.queryset.model._meta.label_lower in BRANCH_PATHS
            ):
                get_object_or_404(
                    self.get_queryset().select_for_update(of=("self",)),
                    pk=self.kwargs["pk"],
                )
            from apps.inventory.models import Lot, Pick, Warehouse

            if isinstance(request.data, dict):
                for key, model in (
                    ("warehouse", Warehouse),
                    ("destination", Warehouse),
                    ("lot", Lot),
                    ("pick", Pick),
                ):
                    if key in request.data:
                        value = str(request.data[key])
                        if not value.isdecimal() or len(value) > 18:
                            raise PermissionDenied("Invalid branch reference.")
                        get_object_or_404(
                            in_branch(
                                model.objects.filter(company_id=membership.company_id),
                                membership.branch_id,
                            ),
                            pk=int(value),
                        )

    def roles_for_action(self) -> tuple:
        return self.allowed_roles if self.action in ("list", "retrieve") else ()


class CompanyViewSet(CompanyAccess, viewsets.ReadOnlyModelViewSet):
    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset.none()
        return in_branch(
            self.queryset.filter(company_id=self.kwargs["company_id"]),
            self.membership.branch_id,
        )

    def get_serializer_context(self) -> dict:
        return {
            **super().get_serializer_context(),
            "company_id": self.kwargs.get("company_id"),
            "role": getattr(self, "role", None),
        }


class MasterViewSet(mixins.CreateModelMixin, mixins.UpdateModelMixin, CompanyViewSet):
    http_method_names = ("get", "post", "patch", "head", "options")
    search_fields = ("name",)
    ordering_fields = ("name", "id")
    ordering = ("name",)
    allowed_roles = ("sales", "accountant", "warehouse")

    def get_queryset(self):
        rows = super().get_queryset()
        active = self.request.query_params.get("active")
        if self.action == "list" and active in ("true", "false"):
            rows = rows.filter(active=active == "true")
        return rows

    def perform_create(self, serializer) -> None:
        try:
            with transaction.atomic():
                serializer.save(company_id=self.kwargs["company_id"])
        except IntegrityError as exc:
            raise Conflict(
                "Name or SKU already exists in this company.", "duplicate"
            ) from exc

    perform_update = perform_create

    @extend_schema(request=None)
    @action(detail=True, methods=["post"])
    def archive(self, request, **kwargs) -> Response:
        row = self.get_object()
        row.active = False
        row.save(update_fields=["active"])
        return Response(self.get_serializer(row).data)
