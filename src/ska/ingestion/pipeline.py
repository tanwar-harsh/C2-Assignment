from qdrant_client import QdrantClient

from ska.config import Settings
from ska.ingestion.chunker import chunk_document
from ska.ingestion.embedder import Embedder
from ska.ingestion.loader import latest_versions, load_documents
from ska.retrieval.index import ChunkIndex


def run_ingest(
    settings: Settings,
    embedder: Embedder,
    client: QdrantClient,
    strategy: str | None = None,
    collection: str | None = None,
) -> int:
    docs = load_documents(settings.corpus_dir)  # raises before the index is touched
    latest = latest_versions(docs)
    strat = strategy or settings.chunk_strategy
    chunks = [c for d in docs for c in chunk_document(d, latest, strat)]  # type: ignore[arg-type]
    vectors = embedder.embed_documents([c.embed_text for c in chunks])
    ChunkIndex(client, collection or settings.collection).rebuild(chunks, vectors)
    return len(chunks)
