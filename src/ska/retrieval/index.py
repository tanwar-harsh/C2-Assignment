import dataclasses
import uuid

from qdrant_client import QdrantClient, models

from ska.config import Settings
from ska.models import Chunk

_FIELDS = {f.name for f in dataclasses.fields(Chunk)}


def make_qdrant_client(settings: Settings) -> QdrantClient:
    if settings.qdrant_url:
        return QdrantClient(url=settings.qdrant_url)
    return QdrantClient(path=str(settings.qdrant_path))


def _to_chunk(payload: dict) -> Chunk:
    return Chunk(**{k: payload[k] for k in _FIELDS})


def _filter(teams: frozenset[str], *extra: models.FieldCondition) -> models.Filter:
    return models.Filter(
        must=[
            models.FieldCondition(key="team", match=models.MatchAny(any=sorted(teams))),
            models.FieldCondition(key="is_latest", match=models.MatchValue(value=True)),
            *extra,
        ]
    )


class ChunkIndex:
    def __init__(self, client: QdrantClient, collection: str) -> None:
        self.client = client
        self.collection = collection

    def rebuild(self, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("chunks and vectors differ in length")
        if self.client.collection_exists(self.collection):
            self.client.delete_collection(self.collection)
        dim = len(vectors[0]) if vectors else 1
        self.client.create_collection(
            self.collection,
            vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE),
        )
        for field, schema in (
            ("team", models.PayloadSchemaType.KEYWORD),
            ("is_latest", models.PayloadSchemaType.BOOL),
            ("doc_id", models.PayloadSchemaType.KEYWORD),
            ("section_id", models.PayloadSchemaType.KEYWORD),
        ):
            self.client.create_payload_index(self.collection, field, schema)
        points = [
            models.PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, c.chunk_id)),
                vector=v,
                payload=dataclasses.asdict(c),
            )
            for c, v in zip(chunks, vectors, strict=True)
        ]
        for i in range(0, len(points), 256):
            self.client.upsert(self.collection, points[i : i + 256])

    def dense_search(
        self, vector: list[float], teams: frozenset[str], limit: int
    ) -> list[tuple[Chunk, float]]:
        if not teams:
            return []
        res = self.client.query_points(
            self.collection,
            query=vector,
            query_filter=_filter(teams),
            limit=limit,
            with_payload=True,
        )
        return [(_to_chunk(p.payload), p.score) for p in res.points]

    def chunks(self, teams: frozenset[str]) -> list[Chunk]:
        if not teams:
            return []
        out: list[Chunk] = []
        offset = None
        while True:
            points, offset = self.client.scroll(
                self.collection,
                scroll_filter=_filter(teams),
                limit=256,
                offset=offset,
                with_payload=True,
            )
            out.extend(_to_chunk(p.payload) for p in points)
            if offset is None:
                return out

    def get(self, doc_id: str, section_id: str, teams: frozenset[str]) -> Chunk | None:
        if not teams:
            return None
        points, _ = self.client.scroll(
            self.collection,
            scroll_filter=_filter(
                teams,
                models.FieldCondition(key="doc_id", match=models.MatchValue(value=doc_id)),
                models.FieldCondition(key="section_id", match=models.MatchValue(value=section_id)),
            ),
            limit=1,
            with_payload=True,
        )
        return _to_chunk(points[0].payload) if points else None
