import pytest

from ska.config import Settings, get_settings


@pytest.fixture(autouse=True)
def _pepper(monkeypatch):
    monkeypatch.setenv("SKA_KEY_PEPPER", "test-pepper")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def settings(tmp_path):
    return Settings(
        _env_file=None,
        key_pepper="test-pepper",
        corpus_dir=tmp_path / "corpus",
        qdrant_path=tmp_path / "qdrant",
        key_db_path=tmp_path / "keys.sqlite",
        audit_log_path=tmp_path / "log" / "audit.jsonl",
        test_keys_path=tmp_path / "secrets" / "test_keys.env",
        min_latency_ms=0,
    )


@pytest.fixture
def mem_client():
    from qdrant_client import QdrantClient

    return QdrantClient(":memory:")


@pytest.fixture
def index(settings, mem_client):
    from pathlib import Path

    from ska.ingestion.pipeline import run_ingest
    from ska.retrieval.index import ChunkIndex
    from tests.fakes import FakeEmbedder

    real = settings.model_copy(update={"corpus_dir": Path("data/corpus")})
    run_ingest(real, FakeEmbedder(), mem_client)
    return ChunkIndex(mem_client, real.collection)


@pytest.fixture
def keys(settings):
    from ska.auth.keys import KeyStore, seed_test_keys

    store = KeyStore(settings.key_db_path, settings.key_pepper)
    return seed_test_keys(store, settings.test_keys_path)


@pytest.fixture
def llm():
    from tests.fakes import FakeChatModel

    return FakeChatModel()


@pytest.fixture
def make_ask_app(index, settings, keys):
    from ska.agent.graph import build_agent
    from ska.api.app import create_app
    from ska.audit.logger import AuditLogger
    from ska.auth.keys import KeyStore
    from ska.retrieval.service import KnowledgeService
    from tests.fakes import FakeEmbedder, FakeReranker

    def _make(llm):
        service = KnowledgeService(index, FakeEmbedder(), FakeReranker(), settings)
        return create_app(
            settings,
            service=service,
            key_store=KeyStore(settings.key_db_path, settings.key_pepper),
            audit=AuditLogger(settings.audit_log_path),
            agent=build_agent(service, llm, settings),
        )

    return _make


@pytest.fixture
def client(make_ask_app, llm):
    from starlette.testclient import TestClient

    with TestClient(make_ask_app(llm)) as c:
        yield c


@pytest.fixture
def client_with_down_llm(make_ask_app):
    from starlette.testclient import TestClient

    from ska.agent.llm import LLMUnavailableError
    from tests.fakes import FakeChatModel

    with TestClient(make_ask_app(FakeChatModel(error=LLMUnavailableError("down")))) as c:
        yield c
