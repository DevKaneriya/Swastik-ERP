from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.response import Response

from .services import Conflict, execute_once
from .views import CompanyViewSet


class Result(serializers.Serializer):
    id = serializers.IntegerField()
    number = serializers.CharField(required=False)


def command(form=None, created=False):
    return extend_schema(
        request=form,
        responses={201 if created else 200: Result},
        parameters=[
            OpenApiParameter(
                "Idempotency-Key", str, OpenApiParameter.HEADER, required=True
            )
        ],
    )


def locked(model, company_id: int, pk: int):
    return get_object_or_404(
        model.objects.select_for_update(), company_id=company_id, pk=pk
    )


def require(condition: bool, message: str) -> None:
    if not condition:
        raise Conflict(message)


class CommandViewSet(CompanyViewSet):
    """Keep retries, validation and transaction boundaries consistent across named actions."""

    write_roles = ()

    def roles_for_action(self) -> tuple:
        if self.request.method == "POST":
            return self.write_roles
        return self.allowed_roles

    def run(self, form, operation) -> Response:
        def apply():
            data = {}
            if form:
                serializer = form(
                    data=self.request.data, context=self.get_serializer_context()
                )
                serializer.is_valid(raise_exception=True)
                data = serializer.validated_data
            row = operation(**data)
            return {
                "id": row.pk,
                **({"number": row.number} if hasattr(row, "number") else {}),
            }

        try:
            with transaction.atomic():
                result = execute_once(
                    self.request,
                    self.kwargs["company_id"],
                    f"{self.basename}.{self.action}",
                    apply,
                )
        except IntegrityError as exc:
            raise Conflict(
                "Record already exists or violates a data constraint."
            ) from exc
        return Response(result, status=201 if self.action == "create" else 200)
