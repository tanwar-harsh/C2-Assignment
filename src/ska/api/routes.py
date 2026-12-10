import time
from typing import Annotated

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StringConstraints

from ska.agent.graph import run_agent
from ska.agent.llm import LLMUnavailableError
from ska.audit.logger import AuditEvent
from ska.constants import UNAVAILABLE_BODY
from ska.models import Citation

router = APIRouter()


class AskRequest(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]


class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    refused: bool
    request_id: str


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/ask", response_model=AskResponse)
def ask(body: AskRequest, request: Request):
    # Sync handler: the blocking LLM/embedding calls run in FastAPI's threadpool.
    started = time.monotonic()
    principal = request.state.principal
    request_id = request.state.request_id
    app_state = request.app.state

    def log(outcome: str, doc_ids: list[str]) -> None:
        app_state.audit.log(
            AuditEvent(
                request_id=request_id,
                interface="api",
                tool="ask",
                query=body.question,
                outcome=outcome,
                key_id=principal.key_id,
                team=principal.team,
                doc_ids=doc_ids,
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        )

    try:
        result = run_agent(app_state.agent, principal, body.question)
    except LLMUnavailableError:
        log("error", [])
        return JSONResponse(UNAVAILABLE_BODY, status_code=503)
    except Exception:  # noqa: BLE001 - fail closed: audited, generic body, no stack trace to the client
        log("error", [])
        return JSONResponse(UNAVAILABLE_BODY, status_code=503)
    log(
        "refused" if result.refused else "answered",
        list(dict.fromkeys(c.doc_id for c in result.citations)),
    )
    return AskResponse(
        answer=result.answer,
        citations=result.citations,
        refused=result.refused,
        request_id=request_id,
    )
