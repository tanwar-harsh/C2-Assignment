from typing import TypedDict

from ska.models import Principal, SearchHit


class AgentState(TypedDict, total=False):
    question: str
    principal: Principal
    route: str
    query: str
    rewrite_count: int
    hits: list[SearchHit]
    relevant: bool
    answerable: bool
    answer: str
    citations: list[str]
    refused: bool
