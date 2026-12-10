import re
from html import escape

from ska.agent.llm import ChatModel
from ska.agent.prompts import (
    GENERATE_SYSTEM,
    GRADE_SYSTEM,
    REWRITE_SYSTEM,
    ROUTE_SYSTEM,
    GeneratedAnswer,
    GradeDecision,
    RewriteResult,
    RouteDecision,
)
from ska.agent.state import AgentState
from ska.config import Settings
from ska.constants import REFUSAL_TEXT
from ska.models import SearchHit
from ska.retrieval.service import KnowledgeService

_POINTER_RE = re.compile(
    r"does not (?:cover|set out|give|include|contain)|not covered|"
    r"\bask the (?:team|department)\b|\bcontact the (?:team|department)\b",
    re.IGNORECASE,
)


def is_pointer_chunk(h: SearchHit) -> bool:
    """A chunk that only says a topic is NOT covered / points to another team."""
    lead = re.split(r"(?<=[.!?])\s", h.chunk.text.strip(), maxsplit=1)[0]
    return bool(_POINTER_RE.search(f"{h.chunk.section_title}\n{lead}"))


def _frame(text: str) -> str:
    """Stop chunk text from closing or opening a <doc> frame."""
    return text.replace("<doc", "&lt;doc").replace("</doc", "&lt;/doc")


def render_docs(hits: list[SearchHit]) -> str:
    return "\n".join(
        f'<doc id="{h.chunk.chunk_id}" title="{escape(h.chunk.title, quote=True)}" '
        f'section="{escape(h.chunk.section_title, quote=True)}">{_frame(h.chunk.text)}</doc>'
        for h in hits
    )


def make_nodes(service: KnowledgeService, llm: ChatModel, settings: Settings) -> dict:
    def route(state: AgentState) -> dict:
        d = llm.complete_json(ROUTE_SYSTEM, state["question"], RouteDecision)
        return {"route": d.route}

    def retrieve(state: AgentState) -> dict:
        hits = service.search(state["principal"], state["query"])
        return {"hits": hits}

    def grade(state: AgentState) -> dict:
        hits = state.get("hits", [])
        relevant = bool(hits) and hits[0].score >= settings.relevance_threshold
        if relevant:
            user = f"Question: {state['question']}\n\n{render_docs(hits)}"
            relevant = llm.complete_json(GRADE_SYSTEM, user, GradeDecision).relevant
        return {"relevant": relevant}

    def rewrite(state: AgentState) -> dict:
        r = llm.complete_json(REWRITE_SYSTEM, state["question"], RewriteResult)
        return {"query": r.query, "rewrite_count": state.get("rewrite_count", 0) + 1}

    def generate(state: AgentState) -> dict:
        user = f"Question: {state['question']}\n\n{render_docs(state['hits'])}"
        g = llm.complete_json(GENERATE_SYSTEM, user, GeneratedAnswer)
        return {"answer": g.answer, "citations": g.citations, "answerable": g.answerable}

    def verify(state: AgentState) -> dict:
        ids = {h.chunk.chunk_id for h in state["hits"]}
        cites = state.get("citations", [])
        cited = [h for h in state["hits"] if h.chunk.chunk_id in cites]
        only_pointers = bool(cited) and all(is_pointer_chunk(h) for h in cited)
        ok = (
            not only_pointers
            and state.get("answerable", False)
            and bool(cites)
            and all(c in ids for c in cites)
            and bool(state.get("answer", "").strip())
        )
        return {"refused": False} if ok else {"refused": True}

    def refuse(_: AgentState) -> dict:
        return {"answer": REFUSAL_TEXT, "citations": [], "refused": True}

    return {
        "route": route,
        "retrieve": retrieve,
        "grade": grade,
        "rewrite": rewrite,
        "generate": generate,
        "verify": verify,
        "refuse": refuse,
    }
