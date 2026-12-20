from django.contrib import admin
from django.urls import include, path
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from apps.organizations.views import CompanyList


@extend_schema(
    responses={
        200: inline_serializer("Health", fields={"status": serializers.CharField()})
    }
)
@api_view(["GET"])
@permission_classes([AllowAny])
def health(request: Request) -> Response:
    return Response({"status": "ok"})


admin.site.site_header = "Swastik ERP administration"
urlpatterns = [
    path("api/v1/", include("config.api")),
    path("admin/", admin.site.urls),
    path("api-auth/", include("rest_framework.urls")),
    path("api/v1/health/", health),
    path("api/v1/companies/", CompanyList.as_view()),
]
