from django.db.models import F, QuerySet
from rest_framework import filters, generics, pagination
from rest_framework.request import Request

from .models import Company
from .serializers import CompanySerializer


class CompanyPagination(pagination.PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100


class CompanyOrdering(filters.OrderingFilter):
    def get_ordering(
        self, request: Request, queryset: QuerySet, view: generics.ListAPIView
    ) -> list[str]:
        fields = super().get_ordering(request, queryset, view)
        if "id" not in fields and "-id" not in fields:
            return [*fields, "id"]
        return fields


class CompanyList(generics.ListAPIView):
    serializer_class = CompanySerializer
    pagination_class = CompanyPagination
    filter_backends = (filters.SearchFilter, CompanyOrdering)
    search_fields = ("name", "code")
    ordering_fields = ("name", "code", "id")
    ordering = ("name",)

    def get_queryset(self) -> QuerySet[Company]:
        # Both conditions must match the same membership row.
        if getattr(self, "swagger_fake_view", False):
            return Company.objects.none()
        return Company.objects.filter(
            memberships__user=self.request.user, memberships__active=True
        ).annotate(role=F("memberships__role"), hr_access=F("memberships__hr_access"))
