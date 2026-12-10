from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel

from ska.agent.llm import ChatModel
from ska.agent.nodes import make_nodes
from ska.agent.state import AgentState
from ska.config import Settings
from ska.constants import REFUSAL_TEXT
from ska.models import Citation, Principal
from ska.retrieval.service import KnowledgeService


class AgentResult(BaseModel):
    answer: str
    citations: list[Citation]
    refused: bool


def build_agent(
    service: KnowledgeService, llm: ChatModel, settings: Settings
) -> CompiledStateGraph:
    nodes = make_nodes(service, llm, settings)
    g = StateGraph(AgentState)
    for name, fn in nodes.items():
        g.add_node(name, fn)
    g.add_edge(START, "route")
    g.add_conditional_edges(
        "route",
        lambda s: "retrieve" if s["route"] == "knowledge" else "refuse",
        {"retrieve": "retrieve", "refuse": "refuse"},
    )
    g.add_edge("retrieve", "grade")

    def after_grade(s: AgentState) -> str:
        if s["relevant"]:
            return "generate"
        return "rewrite" if s.get("rewrite_count", 0) == 0 else "refuse"

    g.add_conditional_edges(
        "grade",
        after_grade,
        {"generate": "generate", "rewrite": "rewrite", "refuse": "refuse"},
    )
    g.add_edge("rewrite", "retrieve")
    g.add_edge("generate", "verify")
    g.add_conditional_edges(
        "verify",
        lambda s: "refuse" if s["refused"] else "done",
        {"refuse": "refuse", "done": END},
    )
    g.add_edge("refuse", END)
    return g.compile()


def run_agent(agent: CompiledStateGraph, principal: Principal, question: str) -> AgentResult:
    final = agent.invoke(
        {
            "question": question,
            "principal": principal,
            "query": question,
            "rewrite_count": 0,
            "hits": [],
            "citations": [],
            "refused": False,
        }
    )
    if final["refused"]:
        return AgentResult(answer=REFUSAL_TEXT, citations=[], refused=True)
    by_id = {h.chunk.chunk_id: h.chunk for h in final["hits"]}
    seen: dict[tuple[str, str], Citation] = {}
    for cid in final["citations"]:
        c = by_id[cid]
        seen.setdefault(
            (c.doc_id, c.section_id),
            Citation(c.doc_id, c.title, c.version, c.section_id, c.section_title),
        )
    return AgentResult(answer=final["answer"], citations=list(seen.values()), refused=False)
