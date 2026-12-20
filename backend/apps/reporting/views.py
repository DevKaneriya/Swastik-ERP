from django.conf import settings
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import serializers as s
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from apps.common.views import CompanyAccess
from apps.finance.services import money, today
from apps.organizations.models import Membership

from . import reports
from .drafts import extract
from .exports import export
from .models import SavedReport

FINANCE = ("owner", "accountant")
PATHS = {
    "receivables": "invoices",
    "payables": "supplier-bills",
    "sales": "invoices",
    "trial": "journals",
    "profit_and_loss": "journals",
    "balance_sheet": "journals",
    "cash_flow": "journals",
    "attendance": "attendance",
    "cash": "payments",
    "stock": "inventory/balances",
    "forecast": "inventory/balances",
    "purchases": "purchase-orders",
    "people": "payslips",
    "work": "projects",
}


class Filters(s.Serializer):
    kind = s.ChoiceField(choices=list(PATHS), default="receivables")
    party = s.CharField(required=False, max_length=150)
    sku = s.CharField(required=False, max_length=80)
    start = s.DateField(required=False)
    end = s.DateField(required=False)
    lead = s.IntegerField(min_value=1, max_value=365, default=7)
    warehouse = s.IntegerField(required=False, min_value=1)
    branch = s.IntegerField(required=False, min_value=1)
    download = s.ChoiceField(choices=["csv", "xlsx", "pdf"], required=False)

    def validate(self, attrs):
        if attrs.get("start") and attrs.get("end") and attrs["start"] > attrs["end"]:
            raise s.ValidationError("Start must be on or before end.")
        if attrs["kind"] == "balance_sheet" and "start" in attrs:
            raise s.ValidationError("A balance sheet uses only a through date.")
        allowed = {
            "party": {"receivables", "payables", "purchases", "sales"},
            "sku": {"stock", "forecast", "purchases"},
            "branch": {"stock", "forecast"},
            "warehouse": {"stock", "forecast"},
        }
        for key, kinds in allowed.items():
            if key in attrs and attrs["kind"] not in kinds:
                raise s.ValidationError(f"{key} is not supported for this report.")
        if attrs["kind"] in ("people", "work", "forecast") and (
            "start" in attrs or "end" in attrs
        ):
            raise s.ValidationError("This report does not use a date range.")
        return attrs


class Question(s.Serializer):
    question = s.CharField(max_length=240)


class InvoiceUpload(s.Serializer):
    file = s.FileField()


def result(membership, request, p):
    company = membership.company_id
    role = membership.role
    kind = p["kind"]
    if kind == "attendance":
        records = reports.attendance(
            company, request.user, role == "hr" or membership.hr_access, p
        )
    elif kind == "people":
        records = reports.people(
            company, request.user, role == "hr" or membership.hr_access
        )
    elif kind == "work":
        records = reports.work(company, request.user, request)
    elif kind in ("stock", "forecast"):
        if role not in (*FINANCE, "warehouse") and not (
            role == "sales" and kind == "stock"
        ):
            raise PermissionDenied()
        if membership.branch_id:
            if p.get("branch", membership.branch_id) != membership.branch_id:
                raise PermissionDenied()
            p = {**p, "branch": membership.branch_id}
        records = reports.stock(company, kind, p)
    elif role not in FINANCE:
        raise PermissionDenied()
    elif kind in ("profit_and_loss", "balance_sheet"):
        records = reports.statement(company, kind, p)
    elif kind == "cash_flow":
        records = reports.cash_flow(company, p)
    elif kind == "trial":
        records = reports.trial(company, p)
    elif kind == "cash":
        records = reports.cash(company, p)
    elif kind == "purchases":
        records = reports.purchases(company, p)
    else:
        records = reports.invoices(company, kind, p)
    rows = list(records)
    totals = {}
    for key in {
        "receivables": ["amount"],
        "payables": ["amount"],
        "sales": ["net", "cost", "margin"],
        "trial": ["debit", "credit"],
        "profit_and_loss": ["profit"],
        "balance_sheet": ["assets", "liabilities_and_equity"],
        "cash_flow": ["incoming", "outgoing", "net_change"],
        "cash": ["incoming", "outgoing"],
        "people": ["net"],
    }.get(kind, []):
        totals[key] = str(money(sum(r[key] for r in rows)))
    message = f"{len(rows)} matching records." if rows else "No matching records."
    if kind in ("receivables", "payables"):
        message = (
            f"{len(rows)} open document{'s' if len(rows) != 1 else ''} · INR {totals['amount']}"
            if rows
            else "No matching open invoices or bills."
        )
    return {
        "company": membership.company.name,
        "as_of": today(),
        "kind": kind,
        "path": PATHS[kind],
        "results": rows,
        "filters": {
            k: v
            for k, v in p.items()
            if k not in ("kind", "download") and (k != "lead" or kind == "forecast")
        },
        "message": message,
        "totals": totals,
        "assistant": settings.ASSISTANT_ENABLED,
    }


class SaveReport(s.Serializer):
    name = s.CharField(max_length=80)
    filters = Filters()
    frequency = s.ChoiceField(choices=["daily", "weekly", "manual"])


class Reports(CompanyAccess, viewsets.GenericViewSet):
    filter_backends = ()
    pagination_class = None
    serializer_class = Filters
    allowed_roles = tuple(Membership.Role.values)

    def roles_for_action(self):
        return FINANCE if self.action in ("ask", "draft") else self.allowed_roles

    @extend_schema(request=SaveReport, responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["get", "post"])
    def saved(self, request, company_id):
        saved = SavedReport.objects.filter(membership=self.membership)
        if request.method == "GET":
            return Response(
                {
                    "results": list(
                        saved.order_by("name").values(
                            "id", "name", "filters", "frequency", "last_run"
                        )
                    )
                }
            )
        form = SaveReport(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        filters = data["filters"]
        filters.pop("download", None)
        result(self.membership, request, filters)
        view, _ = SavedReport.objects.update_or_create(
            membership=self.membership,
            name=data["name"],
            defaults={
                "filters": {key: str(value) for key, value in filters.items()},
                "frequency": data["frequency"],
                "next_run": today() if data["frequency"] != "manual" else None,
                "last_run": None,
            },
        )
        return Response({"id": view.pk})

    @extend_schema(responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["delete"])
    def forget(self, request, company_id, pk):
        get_object_or_404(SavedReport, membership=self.membership, pk=pk).delete()
        return Response({"removed": True})

    @extend_schema(parameters=[Filters], responses=OpenApiTypes.OBJECT)
    def list(self, request, company_id):
        form = Filters(data=request.query_params)
        form.is_valid(raise_exception=True)
        p = form.validated_data
        data = result(self.membership, request, p)
        if p.get("download"):
            return export(data, p["kind"], p["download"])
        return Response(data, headers={"Cache-Control": "private, no-store"})

    @extend_schema(request=Question, responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["post"])
    def ask(self, request, company_id):
        form = Question(data=request.data)
        form.is_valid(raise_exception=True)
        if not settings.ASSISTANT_ENABLED:
            return Response({"message": "Assistant disabled. Open a report instead."})
        question = form.validated_data["question"].lower().rstrip("?.!")
        intents = {
            "who still owes us money": "receivables",
            "who owes us money": "receivables",
            "who do we owe": "payables",
            "draft reminders": "receivables",
            "show unusual payments": "cash",
            "show sales margin": "sales",
        }
        if question not in intents:
            return Response(
                {
                    "message": "No approved report answers this question. Ask about open invoices, bills, sales margin or unusual payments. No changes made."
                }
            )
        data = result(self.membership, request, {"kind": intents[question]})
        if question == "draft reminders":
            for row in data["results"]:
                row["draft"] = (
                    f"Hello {row['party']}, our records show INR {row['amount']} open on {row['source']}, due {row['due']}. Please confirm payment status."
                )
        return Response(data, headers={"Cache-Control": "private, no-store"})

    @extend_schema(request=InvoiceUpload, responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["post"], parser_classes=[MultiPartParser])
    def draft(self, request, company_id):
        form = InvoiceUpload(data=request.data)
        form.is_valid(raise_exception=True)
        return Response(
            extract(form.validated_data["file"], company_id),
            headers={"Cache-Control": "private, no-store"},
        )
