from django.conf import settings
from django.db import transaction
from django.middleware.csrf import get_token, rotate_token
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.serializers import (
    TokenObtainPairSerializer,
    TokenRefreshSerializer,
)
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken, TokenError

from .models import User

COOKIE = "swastik_refresh"
PATH = "/api/v1/auth/"
access_schema = inline_serializer("Access", fields={"access": serializers.CharField()})


def credentials(tokens: dict) -> Response:
    response = Response({"access": tokens["access"]})
    response["Cache-Control"] = "no-store"
    response.set_cookie(
        COOKIE,
        tokens["refresh"],
        path=PATH,
        httponly=True,
        secure=not settings.DEBUG,
        samesite="Strict",
        max_age=int(RefreshToken.lifetime.total_seconds()),
    )
    return response


class PublicAuth(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "auth"

    def initial(self, request, *args, **kwargs) -> None:
        super().initial(request, *args, **kwargs)
        SessionAuthentication().enforce_csrf(request)

    def get_authenticate_header(self, request) -> str:
        return "Bearer"


class Csrf(PublicAuth):
    throttle_scope = "csrf"

    @extend_schema(
        responses={
            200: inline_serializer("Csrf", fields={"csrf": serializers.CharField()})
        }
    )
    def get(self, request) -> Response:
        return Response({"csrf": get_token(request)})


class Login(PublicAuth):
    @extend_schema(request=TokenObtainPairSerializer, responses={200: access_schema})
    def post(self, request) -> Response:
        form = TokenObtainPairSerializer(
            data=request.data, context={"request": request}
        )
        form.is_valid(raise_exception=True)
        rotate_token(request)
        return credentials(form.validated_data)


def locked_refresh(request) -> RefreshToken:
    # Serialize rotation and logout for this token, then recheck revocation.
    token = RefreshToken(request.COOKIES.get(COOKIE, ""))
    OutstandingToken.objects.select_for_update().get(jti=token["jti"])
    token.check_blacklist()
    return token


class Refresh(PublicAuth):
    @extend_schema(request=None, responses={200: access_schema})
    @transaction.atomic
    def post(self, request) -> Response:
        try:
            token = locked_refresh(request)
            form = TokenRefreshSerializer(data={"refresh": str(token)})
            form.is_valid(raise_exception=True)
            return credentials(form.validated_data)
        except (TokenError, OutstandingToken.DoesNotExist, User.DoesNotExist) as exc:
            raise AuthenticationFailed(
                "Sign in again.", code="invalid_refresh"
            ) from exc


class Logout(PublicAuth):
    throttle_scope = "logout"

    @extend_schema(request=None, responses={204: None})
    @transaction.atomic
    def post(self, request) -> Response:
        try:
            locked_refresh(request).blacklist()
        except (TokenError, OutstandingToken.DoesNotExist):
            pass
        response = Response(status=204)
        response.delete_cookie(COOKIE, path=PATH, samesite="Strict")
        return response


class Me(APIView):
    @extend_schema(
        responses={
            200: inline_serializer(
                "Identity",
                fields={
                    "id": serializers.IntegerField(),
                    "username": serializers.CharField(),
                },
            )
        }
    )
    def get(self, request) -> Response:
        return Response({"id": request.user.pk, "username": request.user.username})
