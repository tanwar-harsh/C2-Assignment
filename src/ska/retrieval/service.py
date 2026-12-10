import re

from rank_bm25 import BM25Okapi

from ska.access import allowed_teams
from ska.config import Settings
from ska.ingestion.embedder import Embedder
from ska.models import Chunk, Principal, SearchHit, SourceInfo
from ska.retrieval.index import ChunkIndex
from ska.retrieval.reranker import Reranker

_MAX_ID_LEN = 200


class NotFoundError(Exception):
    """Raised for every not-found cause (missing, restricted, superseded, malformed)."""

    def __init__(self) -> None:
        super().__init__("not_found")


def rrf(rankings: list[list[str]], k: int = 60) -> list[str]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, cid in enumerate(ranking):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores, key=scores.__getitem__, reverse=True)


def _tokens(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def _check(chunk: Chunk, teams: frozenset[str]) -> Chunk:
    """Defence in depth: a violation is a bug, never silently filtered."""
    if chunk.team not in teams or not chunk.is_latest:
        raise RuntimeError("access-control invariant violated")
    return chunk


class KnowledgeService:
    def __init__(
        self, index: ChunkIndex, embedder: Embedder, reranker: Reranker, settings: Settings
    ) -> None:
        self.index = index
        self.embedder = embedder
        self.reranker = reranker
        self.settings = settings

    def search(self, principal: Principal, query: str, k: int | None = None) -> list[SearchHit]:
        if not query.strip():
            return []
        teams = allowed_teams(principal.team)
        n = self.settings.candidate_k
        by_id: dict[str, Chunk] = {}

        dense = self.index.dense_search(self.embedder.embed_query(query), teams, n)
        dense_ids = []
        for chunk, _ in dense:
            by_id[chunk.chunk_id] = _check(chunk, teams)
            dense_ids.append(chunk.chunk_id)

        corpus = [_check(c, teams) for c in self.index.chunks(teams)]
        bm25_ids: list[str] = []
        q_tokens = _tokens(query)
        if corpus and q_tokens:
            bm25 = BM25Okapi([_tokens(c.embed_text) for c in corpus])
            scores = bm25.get_scores(q_tokens)
            ranked = sorted(range(len(corpus)), key=lambda i: scores[i], reverse=True)[:n]
            for i in ranked:
                if scores[i] > 0:
                    by_id[corpus[i].chunk_id] = corpus[i]
                    bm25_ids.append(corpus[i].chunk_id)

        fused = rrf([dense_ids, bm25_ids])
        if not fused:
            return []
        cands = [by_id[cid] for cid in fused]
        rerank = self.reranker.score(query, [c.embed_text for c in cands])
        hits = sorted(zip(cands, rerank, strict=True), key=lambda x: x[1], reverse=True)
        limit = k or self.settings.retrieval_k
        return [SearchHit(_check(c, teams), float(s)) for c, s in hits[:limit]]

    def get_section(self, principal: Principal, doc_id: str, section_id: str) -> Chunk:
        if len(doc_id) > _MAX_ID_LEN or len(section_id) > _MAX_ID_LEN:
            raise NotFoundError
        teams = allowed_teams(principal.team)
        chunk = self.index.get(doc_id, section_id, teams)
        if chunk is None:
            raise NotFoundError
        return _check(chunk, teams)

    def list_sources(self, principal: Principal) -> list[SourceInfo]:
        teams = allowed_teams(principal.team)
        seen: dict[str, SourceInfo] = {}
        for c in self.index.chunks(teams):
            _check(c, teams)
            seen.setdefault(c.doc_id, SourceInfo(c.doc_id, c.title, c.team, c.version, c.date))
        return sorted(seen.values(), key=lambda s: (s.title, s.doc_id))
