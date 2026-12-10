import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from mcp.server.transport_security import TransportSecuritySettings

from ska.api.middleware import SecurityMiddleware
from ska.api.routes import router
from ska.audit.logger import AuditEvent, AuditLogger
from ska.auth.keys import KeyStore
from ska.config import Settings, get_settings
from ska.mcp_server.server import build_mcp, http_principal
from ska.retrieval.service import KnowledgeService


@dataclass
class Runtime:
    service: KnowledgeService
    key_store: KeyStore
    audit: AuditLogger


def build_runtime(settings: Settings) -> Runtime:
    from ska.ingestion.embedder import OllamaEmbedder
    from ska.retrieval.index import ChunkIndex, make_qdrant_client
    from ska.retrieval.reranker import CrossEncoderReranker

    index = ChunkIndex(make_qdrant_client(settings), settings.collection)
    service = KnowledgeService(
        index,
        OllamaEmbedder(settings.ollama_base_url, settings.embed_model),
        CrossEncoderReranker(settings.reranker_model),
        settings,
    )
    return Runtime(
        service,
        KeyStore(settings.key_db_path, settings.key_pepper),
        AuditLogger(settings.audit_log_path),
    )


def create_app(
    settings: Settings | None = None,
    *,
    service: KnowledgeService | None = None,
    key_store: KeyStore | None = None,
    audit: AuditLogger | None = None,
    agent=None,
) -> FastAPI:
    settings = settings or get_settings()
    if service is None or key_store is None or audit is None:
        rt = build_runtime(settings)
        service = service or rt.service
        key_store = key_store or rt.key_store
        audit = audit or rt.audit

    if agent is None:
        from ska.agent.graph import build_agent
        from ska.agent.llm import OllamaChatModel

        agent = build_agent(
            service, OllamaChatModel(settings.ollama_base_url, settings.llm_model), settings
        )

    mcp = build_mcp(service, audit, http_principal)
    # Auth is the API key (middleware); the Host allow-list adds DNS-rebinding protection (D-018).
    mcp_app = mcp.streamable_http_app(
        streamable_http_path="/",
        json_response=True,
        stateless_http=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[h.strip() for h in settings.mcp_allowed_hosts.split(",") if h.strip()],
            allowed_origins=[],
        ),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        async with mcp.session_manager.run():
            yield

    app = FastAPI(title="Secure Knowledge Assistant", lifespan=lifespan)
    app.state.service, app.state.key_store, app.state.audit = service, key_store, audit
    app.state.settings, app.state.agent = settings, agent
    app.include_router(router)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError):
        principal = getattr(request.state, "principal", None)
        audit.log(
            AuditEvent(
                request_id=getattr(request.state, "request_id", uuid.uuid4().hex),
                interface="api",
                tool="ask" if request.url.path == "/ask" else request.url.path,
                query=None,
                outcome="error",
                key_id=getattr(principal, "key_id", None),
                team=getattr(principal, "team", None),
            )
        )
        return await request_validation_exception_handler(request, exc)

    app.mount("/mcp", mcp_app)
    app.add_middleware(
        SecurityMiddleware,
        key_store=key_store,
        audit=audit,
        min_latency_ms=settings.min_latency_ms,
    )
    return app


def __getattr__(name: str):
    # Lazy module-level `app` so importing this module never needs Ollama/models.
    if name == "app":
        global _app
        if _app is None:
            _app = create_app()
        return _app
    raise AttributeError(name)


_app: FastAPI | None = None
