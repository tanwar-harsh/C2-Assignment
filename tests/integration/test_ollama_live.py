import pytest

from ska.ingestion.embedder import OllamaEmbedder


@pytest.mark.live
def test_ollama_embedding_dim():
    emb = OllamaEmbedder("http://localhost:11434", "nomic-embed-text")
    assert len(emb.embed_query("hi")) == 768
    assert emb.dim == 768
