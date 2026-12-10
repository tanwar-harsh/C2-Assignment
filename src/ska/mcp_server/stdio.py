import os
import sys
import uuid

from ska.audit.logger import AuditEvent, AuditLogger
from ska.auth.keys import KeyStore
from ska.config import Settings
from ska.mcp_server.server import build_mcp


def run_stdio(settings: Settings) -> int:
    """Serve MCP over stdio as the principal that SKA_API_KEY authenticates (re-checked per call)."""
    store = KeyStore(settings.key_db_path, settings.key_pepper)
    audit = AuditLogger(settings.audit_log_path)
    raw = os.environ.get("SKA_API_KEY")

    def audit_denied(tool: str) -> None:
        audit.log(
            AuditEvent(
                request_id=uuid.uuid4().hex,
                interface="mcp",
                tool=tool,
                query=None,
                outcome="unauthorized",
                latency_ms=0,
            )
        )

    if store.authenticate(raw) is None:
        audit_denied("stdio")
        print("A valid API key is required.", file=sys.stderr)
        return 1

    from ska.api.app import build_runtime

    rt = build_runtime(settings)

    def provider(ctx):
        p = store.authenticate(raw)  # revocation applies to a running session
        if p is None:
            audit_denied("stdio")
            raise PermissionError("A valid API key is required.")
        return p

    build_mcp(rt.service, audit, principal_provider=provider).run("stdio")
    return 0
