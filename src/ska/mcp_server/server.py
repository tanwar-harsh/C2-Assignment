import json
import time
import uuid
from collections.abc import Callable
from typing import Any, Literal

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ska.audit.logger import AuditEvent, AuditLogger
from ska.constants import NOT_FOUND_BODY
from ska.models import Principal
from ska.retrieval.service import KnowledgeService, NotFoundError

SNIPPET_CHARS = 300


def http_principal(ctx: Context) -> Principal:
    return ctx.request_context.request.state.principal


def _request_id(ctx: Context) -> str:
    try:
        return ctx.request_context.request.state.request_id
    except AttributeError:
        return uuid.uuid4().hex


def build_mcp(
    service: KnowledgeService,
    audit: AuditLogger,
    principal_provider: Callable[[Context], Principal],
    interface: Literal["api", "mcp"] = "mcp",
) -> MCPServer:
    mcp = MCPServer("secure-knowledge-assistant")

    def log(ctx, p, tool, query, outcome, doc_ids, started) -> None:
        audit.log(
            AuditEvent(
                request_id=_request_id(ctx),
                interface=interface,
                tool=tool,
                query=query,
                outcome=outcome,
                key_id=p.key_id,
                team=p.team,
                doc_ids=doc_ids,
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        )

    @mcp.tool()
    def search_knowledge(query: str, ctx: Context, k: int = 5) -> list[dict[str, Any]]:
        """Search the documents available to the caller; returns ranked snippets."""
        started = time.monotonic()
        p = principal_provider(ctx)
        try:
            hits = service.search(p, query, k=max(1, min(10, k)))
        except Exception:
            log(ctx, p, "search_knowledge", query, "error", [], started)
            raise
        out = [
            {
                "doc_id": h.chunk.doc_id,
                "title": h.chunk.title,
                "version": h.chunk.version,
                "section_id": h.chunk.section_id,
                "section_title": h.chunk.section_title,
                "snippet": h.chunk.text[:SNIPPET_CHARS],
                "score": h.score,
            }
            for h in hits
        ]
        doc_ids = list(dict.fromkeys(h.chunk.doc_id for h in hits))
        log(ctx, p, "search_knowledge", query, "ok", doc_ids, started)
        return out

    @mcp.tool()
    def get_document_section(doc_id: str, section_id: str, ctx: Context) -> dict[str, Any]:
        """Fetch the full text of one document section by doc_id and section_id."""
        started = time.monotonic()
        p = principal_provider(ctx)
        query = f"{doc_id}/{section_id}"
        try:
            c = service.get_section(p, doc_id, section_id)
        except NotFoundError:
            log(ctx, p, "get_document_section", query, "not_found", [], started)
            raise ToolError(json.dumps(NOT_FOUND_BODY)) from None
        except Exception:
            log(ctx, p, "get_document_section", query, "error", [], started)
            raise
        log(ctx, p, "get_document_section", query, "ok", [c.doc_id], started)
        return {
            "doc_id": c.doc_id,
            "title": c.title,
            "version": c.version,
            "date": c.date,
            "section_id": c.section_id,
            "section_title": c.section_title,
            "text": c.text,
        }

    @mcp.tool()
    def list_sources(ctx: Context) -> list[dict[str, Any]]:
        """List the documents available to the caller."""
        started = time.monotonic()
        p = principal_provider(ctx)
        try:
            sources = service.list_sources(p)
        except Exception:
            log(ctx, p, "list_sources", None, "error", [], started)
            raise
        log(ctx, p, "list_sources", None, "ok", [s.doc_id for s in sources], started)
        return [
            {"doc_id": s.doc_id, "title": s.title, "team": s.team, "version": s.version,
             "date": s.date}
            for s in sources
        ]

    return mcp
