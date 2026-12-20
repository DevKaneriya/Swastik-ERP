from rest_framework.response import Response
from rest_framework.views import exception_handler


def api_exception_handler(exc: Exception, context: dict) -> Response | None:
    """Expose DRF's error code alongside its human-readable message."""
    response = exception_handler(exc, context)
    if response is not None and isinstance(response.data, dict):
        detail = response.data.get("detail")
        if hasattr(detail, "code"):
            response.data["code"] = detail.code
        else:
            response.data = {
                "code": "invalid_input",
                "detail": "Check the submitted fields.",
                "fields": response.data,
            }
    elif response is not None and isinstance(response.data, list):
        response.data = {
            "code": "invalid_input",
            "detail": str(response.data[0]),
            "fields": response.data,
        }
    return response
