"""Structured HTTP tracing without logging credentials or customer evidence."""
import json
import logging
from time import perf_counter
from uuid import uuid4

from fastapi import Request
from fastapi.responses import JSONResponse

API_PREFIX = "/api"
LOGGER_NAME = "uvicorn.error.coode"
logger = logging.getLogger(LOGGER_NAME)
RESOURCE_KEYS = ("asset_id", "diagnostic_id", "invite_id", "member_id", "observation_id", "selection_id")
TRACE_KEYS = ("actor_id", "result_id", "check_count", "checks_to_review", "problem_code")


class StripAccessQuery(logging.Filter):
    """Uvicorn access records otherwise include OIDC callback query parameters."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str):
            record.args = (args[0], args[1], args[2].partition("?")[0], *args[3:])
        return True


access_filter = StripAccessQuery()


def protect_uvicorn_access_logs():
    logging.getLogger("uvicorn.access").addFilter(access_filter)


async def trace_request(request: Request, call_next):
    started = perf_counter()
    request_id = uuid4().hex
    request.state.request_id = request_id
    failure = None
    try:
        response = await call_next(request)
    except Exception as error:
        # Exception messages can include SQL parameters, request data, or credentials.
        failure = type(error).__name__
        response = JSONResponse(
            status_code=500, content={"code": "internal_error", "detail": "Internal server error."},
        )

    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Request-ID"] = request_id
    route = request.scope.get("route")
    template = getattr(route, "path", None)
    # FastAPI can expose the child router's template rather than its included prefix.
    if template and request.url.path.startswith(API_PREFIX + "/") and not template.startswith(API_PREFIX + "/"):
        template = API_PREFIX + template
    record = {
        "event": "http_request_completed",
        "request_id": request_id,
        "method": request.method,
        "route": template,
        "operation": getattr(route, "name", None),
        "status": response.status_code,
        "duration_ms": round((perf_counter() - started) * 1000, 2),
    }
    for key in RESOURCE_KEYS:
        value = str(request.path_params.get(key, ""))
        if value.isascii() and value.isdecimal() and len(value) <= 19:
            record[key] = int(value)
    for key in TRACE_KEYS:
        value = getattr(request.state, key, None)
        if value is not None:
            record[key] = value
    if failure is not None:
        record["error_type"] = failure
    level = logging.ERROR if response.status_code >= 500 else logging.WARNING if response.status_code >= 400 else logging.INFO
    logger.log(level, json.dumps(record, separators=(",", ":")))
    return response
