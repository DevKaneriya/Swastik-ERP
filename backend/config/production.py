"""Same-origin deployment behind a trusted, loopback-only TLS proxy."""

from .settings import *
from .settings import ALLOWED_HOSTS, BASE_DIR, MIDDLEWARE, ImproperlyConfigured, env

DEBUG = False
if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
    raise ImproperlyConfigured("Configure explicit allowed hosts.")
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_TRUSTED_ORIGINS", default=[])
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
STATIC_ROOT = BASE_DIR.parent / ".local" / "static"
STATIC_URL = "/static/"
MIDDLEWARE = [
    MIDDLEWARE[0],
    "whitenoise.middleware.WhiteNoiseMiddleware",
    *MIDDLEWARE[1:],
]
WHITENOISE_ROOT = BASE_DIR.parent / "frontend" / "dist" / "frontend" / "browser"
WHITENOISE_INDEX_FILE = True
