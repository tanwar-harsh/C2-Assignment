import time
import uuid

import anyio
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from ska.audit.logger import AuditEvent, AuditLogger
from ska.auth.keys import KeyStore
from ska.constants import UNAUTHORIZED_BODY

PUBLIC_PATHS = frozenset({"/health", "/docs", "/openapi.json"})


class SecurityMiddleware:
    """Pure ASGI: authenticates X-API-Key, audits failures, enforces a minimum latency."""

    def __init__(
        self, app: ASGIApp, key_store: KeyStore, audit: AuditLogger, min_latency_ms: int
    ) -> None:
        self.app = app
        self.key_store = key_store
        self.audit = audit
        self.min_latency_s = min_latency_ms / 1000.0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in PUBLIC_PATHS:
            await self.app(scope, receive, send)
            return

        started = time.monotonic()
        request_id = uuid.uuid4().hex
        delayed_sent = False

        async def delayed_send(message: Message) -> None:
            nonlocal delayed_sent
            if message["type"] == "http.response.start" and not delayed_sent:
                delayed_sent = True
                remaining = self.min_latency_s - (time.monotonic() - started)
                if remaining > 0:
                    await anyio.sleep(remaining)
            await send(message)

        raw = None
        for name, value in scope["headers"]:
            if name == b"x-api-key":  # ASGI header names are lower-cased
                raw = value.decode("latin-1")
                break
        principal = self.key_store.authenticate(raw)

        if principal is None:
            path = scope["path"]
            self.audit.log(
                AuditEvent(
                    request_id=request_id,
                    interface="mcp" if path.startswith("/mcp") else "api",
                    tool=path,
                    query=None,
                    outcome="unauthorized",
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
            )
            await JSONResponse(UNAUTHORIZED_BODY, status_code=401)(scope, receive, delayed_send)
            return

        state = scope.setdefault("state", {})
        state["principal"] = principal
        state["request_id"] = request_id
        await self.app(scope, receive, delayed_send)
