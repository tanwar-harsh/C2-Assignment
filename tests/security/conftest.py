import httpx
import pytest

from ska.api.app import create_app
from ska.audit.logger import AuditLogger
from ska.auth.keys import KeyStore
from ska.retrieval.service import KnowledgeService
from tests.fakes import FakeEmbedder, FakeReranker


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def make_app(index, settings, keys):
    def _make(**overrides):
        s = settings.model_copy(update=overrides)
        service = KnowledgeService(index, FakeEmbedder(), FakeReranker(), s)
        return create_app(
            s,
            service=service,
            key_store=KeyStore(s.key_db_path, s.key_pepper),
            audit=AuditLogger(s.audit_log_path),
        )

    return _make


async def _client(app):
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
            yield c


@pytest.fixture
async def app_client(make_app):
    async for c in _client(make_app()):
        yield c


@pytest.fixture
async def slow_client(make_app):
    async for c in _client(make_app(min_latency_ms=50)):
        yield c
