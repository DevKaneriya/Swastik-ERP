from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import serializers as s
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)

from .models import User
from .views import COOKIE, PATH, PublicAuth


def active(user):
    return OutstandingToken.objects.filter(
        user=user, expires_at__gt=timezone.now(), blacklistedtoken__isnull=True
    )


class Sessions(APIView):
    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response(
            {
                "results": list(
                    active(request.user)
                    .order_by("-created_at")
                    .values("id", "created_at", "expires_at")
                )
            }
        )


class Revoke(APIView):
    @transaction.atomic
    @extend_schema(request=None, responses=OpenApiTypes.OBJECT)
    def post(self, request, pk):
        token = get_object_or_404(
            OutstandingToken.objects.select_for_update(), pk=pk, user=request.user
        )
        BlacklistedToken.objects.get_or_create(token=token)
        return Response({"revoked": True})


class PasswordForm(s.Serializer):
    current = s.CharField(trim_whitespace=False, max_length=256)
    replacement = s.CharField(trim_whitespace=False, max_length=256)


class Password(APIView):
    @extend_schema(request=PasswordForm, responses=OpenApiTypes.OBJECT)
    @transaction.atomic
    def post(self, request):
        form = PasswordForm(data=request.data)
        form.is_valid(raise_exception=True)
        user = type(request.user).objects.select_for_update().get(pk=request.user.pk)
        data = form.validated_data
        if not user.check_password(data["current"]):
            raise s.ValidationError("Current password did not match.")
        return replace_password(user, data["replacement"])


class ResetForm(s.Serializer):
    username = s.CharField(max_length=150)
    code = s.CharField(max_length=128)
    replacement = s.CharField(trim_whitespace=False, max_length=256)


class Reset(PublicAuth):
    @extend_schema(request=ResetForm, responses=OpenApiTypes.OBJECT)
    @transaction.atomic
    def post(self, request):
        form = ResetForm(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        user = (
            User.objects.select_for_update()
            .filter(username=data["username"], is_active=True)
            .first()
        )
        if not user or not default_token_generator.check_token(user, data["code"]):
            raise s.ValidationError("Invalid or expired recovery code.")
        return replace_password(user, data["replacement"])


def replace_password(user, replacement):
    try:
        validate_password(replacement, user)
    except ValidationError as exc:
        raise s.ValidationError(exc.messages) from exc
    user.set_password(replacement)
    user.save(update_fields=["password"])
    for token in OutstandingToken.objects.select_for_update().filter(
        user=user, expires_at__gt=timezone.now()
    ):
        BlacklistedToken.objects.get_or_create(token=token)
    response = Response({"changed": True})
    response.delete_cookie(COOKIE, path=PATH, samesite="Strict")
    return response
