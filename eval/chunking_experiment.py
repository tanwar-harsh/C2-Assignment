"""Compare `section` (### subsection) and `chapter` (## chapter) chunking on Q15-35.

Indexes the corpus into two throwaway collections of a local embedded Qdrant (var/qdrant_exp),
runs the questions through KnowledgeService.search and reports hit@5 and subsection accuracy.

Usage: python -m eval.chunking_experiment
"""

import re

from eval.run_eval import load_expectations, write_results
from ska.config import Settings, get_settings
from ska.ingestion.embedder import OllamaEmbedder
from ska.ingestion.pipeline import run_ingest
from ska.models import Principal
from ska.retrieval.index import ChunkIndex, make_qdrant_client
from ska.retrieval.reranker import CrossEncoderReranker
from ska.retrieval.service import KnowledgeService

STRATEGIES = ("section", "chapter")


def chapter_of(section_id: str) -> str:
    return section_id.split(".")[0]


def run() -> dict:
    base = get_settings()
    settings = Settings(**{**base.model_dump(), "qdrant_url": None, "qdrant_path": "var/qdrant_exp"})
    client = make_qdrant_client(settings)
    embedder = OllamaEmbedder(settings.ollama_base_url, settings.embed_model)
    reranker = CrossEncoderReranker(settings.reranker_model)
    principal = Principal("exp", "general")
    qs = [e for e in load_expectations() if 15 <= e["id"] <= 35]
    result: dict = {"questions": len(qs), "strategies": {}}

    for strat in STRATEGIES:
        coll = f"ska_exp_{strat}"
        n = run_ingest(settings, embedder, client, strategy=strat, collection=coll)
        service = KnowledgeService(ChunkIndex(client, coll), embedder, reranker,
                                   settings.model_copy(update={"collection": coll}))
        rows = []
        for e in qs:
            hits = service.search(principal, e["question"], k=5)
            want = {(d, str(s)) for d, s in e["citations"]}
            want_ch = {(d, chapter_of(s)) for d, s in want}
            got = [(h.chunk.doc_id, h.chunk.section_id) for h in hits]
            exact_rank = next((i for i, g in enumerate(got, 1) if g in want), None)
            chapter_rank = next(
                (i for i, g in enumerate(got, 1)
                 if (g[0], chapter_of(g[1])) in want_ch and re.match(r"^[\d.]+$|^", g[1])), None)
            rows.append({
                "id": e["id"],
                "expected": sorted(f"{d}/{s}" for d, s in want),
                "top5": [f"{d}/{s}" for d, s in got],
                "chapter_hit": chapter_rank is not None,
                "subsection_hit_at_5": exact_rank is not None,
                "subsection_top1": bool(got) and got[0] in want,
            })
        t = len(rows)
        result["strategies"][strat] = {
            "chunks": n,
            "chapter_hit_at_5": sum(r["chapter_hit"] for r in rows) / t,
            "subsection_hit_at_5": sum(r["subsection_hit_at_5"] for r in rows) / t,
            "subsection_citation_top1": sum(r["subsection_top1"] for r in rows) / t,
            "rows": rows,
        }
        s = result["strategies"][strat]
        print(f"{strat}: chunks={n} chapter@5={s['chapter_hit_at_5']:.2f} "
              f"subsection@5={s['subsection_hit_at_5']:.2f} "
              f"top1-subsection={s['subsection_citation_top1']:.2f}", flush=True)
    path = write_results("chunking", result)
    print(f"Wrote {path}")
    return result


if __name__ == "__main__":
    run()
