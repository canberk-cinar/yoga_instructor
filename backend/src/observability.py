"""JSON logging on stdout and a request-id middleware.

Every request gets an X-Request-ID (taken from the client or generated), kept in a
ContextVar for log lines and the 500 handler, and one access line with method, path,
status and duration. Requests slower than SLOW_REQUEST_MS log at WARNING. Message
texts are never logged here: chat messages may hold health data.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from contextvars import ContextVar
from typing import ClassVar

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
SLOW_REQUEST_MS = 1000
access_log = logging.getLogger("src.access")


def current_request_id() -> str | None:
    return _request_id.get()


class JsonFormatter(logging.Formatter):
    _STD: ClassVar[frozenset[str]] = frozenset(vars(logging.makeLogRecord({})))

    def format(self, record: logging.LogRecord) -> str:
        out = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if rid := _request_id.get():
            out["request_id"] = rid
        out |= {k: v for k, v in vars(record).items() if k not in self._STD and k not in out}
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        return json.dumps(out, ensure_ascii=False, default=str)


def configure_logging(level: str, *, json_logs: bool = True) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(
        JsonFormatter() if json_logs else logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        token = _request_id.set(rid)
        request.state.request_id = rid
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = rid
            return response
        finally:
            ms = round((time.perf_counter() - started) * 1000, 1)
            access_log.log(
                logging.WARNING if ms > SLOW_REQUEST_MS else logging.INFO,
                "request",
                extra={"method": request.method, "path": request.url.path, "status_code": status, "duration_ms": ms},
            )
            _request_id.reset(token)
