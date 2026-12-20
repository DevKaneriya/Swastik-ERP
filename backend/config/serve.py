"""Run from backend with uv run python -m config.serve."""

import os

from waitress import serve

os.environ["DJANGO_SETTINGS_MODULE"] = "config.production"
from config.wsgi import application

if __name__ == "__main__":
    serve(
        application,
        host="127.0.0.1",
        port=int(os.environ.get("ERP_PORT", "18081")),
        trusted_proxy="127.0.0.1",
        trusted_proxy_headers={"x-forwarded-proto"},
        max_request_body_size=2500000,
    )
