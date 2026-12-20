"""Log timings and route names, never query strings, tokens or payloads."""

import logging
from time import perf_counter
from uuid import uuid4

logger = logging.getLogger("swastik.requests")


def request_metrics(get_response):
    def middleware(request):
        started = perf_counter()
        request.request_id = uuid4().hex
        response = get_response(request)
        response["X-Request-ID"] = request.request_id
        if request.path.startswith("/api/"):
            response["Cache-Control"] = "private, no-store"
        elapsed = (perf_counter() - started) * 1000
        if response.status_code >= 500 or elapsed >= 1000:
            logger.warning(
                "request=%s route=%s status=%s ms=%.0f",
                request.request_id,
                getattr(request.resolver_match, "route", "unknown"),
                response.status_code,
                elapsed,
            )
        return response

    return middleware
