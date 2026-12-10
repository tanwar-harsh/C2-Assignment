from pathlib import Path

import pytest

from ska.ingestion.loader import CorpusError
from ska.ingestion.pipeline import run_ingest
from tests.fakes import FakeEmbedder


def test_ingest_returns_count_and_indexes_all_versions(settings, mem_client):
    real = settings.model_copy(update={"corpus_dir": Path("data/corpus")})
    n = run_ingest(real, FakeEmbedder(), mem_client)
    assert n > 200
    assert mem_client.count(real.collection).count == n


def test_chapter_strategy_and_collection_override(settings, mem_client):
    real = settings.model_copy(update={"corpus_dir": Path("data/corpus")})
    n_sec = run_ingest(real, FakeEmbedder(), mem_client)
    n_ch = run_ingest(real, FakeEmbedder(), mem_client, strategy="chapter", collection="alt")
    assert n_ch < n_sec
    assert mem_client.count("alt").count == n_ch
    assert mem_client.count(real.collection).count == n_sec


def test_malformed_corpus_leaves_index_untouched(tmp_path, settings, mem_client):
    real = settings.model_copy(update={"corpus_dir": Path("data/corpus")})
    run_ingest(real, FakeEmbedder(), mem_client)
    count_before = mem_client.count(settings.collection).count
    bad_dir = tmp_path / "bad"
    bad_dir.mkdir()
    (bad_dir / "bad.md").write_text("---\ntitle: X\ndoc_id: x\ndate: 2026-01-01\nversion: 1.0\n---\n## A\nt")
    bad = settings.model_copy(update={"corpus_dir": bad_dir})
    with pytest.raises(CorpusError, match="bad.md"):
        run_ingest(bad, FakeEmbedder(), mem_client)
    assert count_before == mem_client.count(settings.collection).count
