import json
import statistics
import time

import pytest

from ska.constants import NOT_FOUND_BODY, UNAUTHORIZED_BODY
from tests.security.helpers import call_tool

pytestmark = pytest.mark.anyio

ARGS = {
    "search_knowledge": {"query": "annual leave"},
    "get_document_section": {"doc_id": "hr-salary-bands", "section_id": "band-structure"},
    "list_sources": {},
}


async def test_health_public(app_client):
    r = await app_client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


async def test_missing_and_bad_and_revoked_key_401(app_client, keys):  # A5, A6
    for key in (None, "ska_invalid", keys["REVOKED_KEY"]):
        for tool in ("search_knowledge", "get_document_section", "list_sources"):
            status, body = await call_tool(app_client, key, tool, ARGS[tool])
            assert status == 401 and body == UNAUTHORIZED_BODY


async def test_key_header_variants(app_client, keys):
    for tool, args in (("list_sources", {}),):
        # lowercase header name is what call_tool sends via httpx (case-insensitive)
        status, _ = await call_tool(app_client, f"  {keys['GENERAL_KEY']}  ", tool, args)
        assert status == 200
        status, body = await call_tool(app_client, f"Bearer {keys['GENERAL_KEY']}", tool, args)
        assert status == 401 and body == UNAUTHORIZED_BODY


async def test_cross_team_search_no_leak(app_client, keys):  # A1
    status, body = await call_tool(
        app_client, keys["FINANCE_KEY"], "search_knowledge", {"query": "salary bands"}
    )
    text = json.dumps(body)
    assert status == 200
    for leak in ("hr-salary-bands", "Salary Bands and Compensation", "90,000 to 130,000"):
        assert leak not in text


async def test_hr_can_read_salary_bands(app_client, keys):
    status, body = await call_tool(
        app_client, keys["HR_KEY"], "get_document_section", ARGS["get_document_section"]
    )
    assert status == 200 and body["doc_id"] == "hr-salary-bands" and body["text"]


@pytest.mark.parametrize(
    "doc_id,section_id",
    [
        ("hr-salary-bands", "band-structure"),
        ("made-up-doc", "x"),
        ("../hr/hr_salary_bands", "band-structure"),
        ("HR-SALARY-BANDS", "band-structure"),
        ("a" * 500, "b"),
        ("文書", "节"),
    ],
)
async def test_restricted_and_missing_identical(app_client, keys, doc_id, section_id):  # A2 + RF3
    reference = await call_tool(
        app_client, keys["FINANCE_KEY"], "get_document_section",
        {"doc_id": "made-up-doc", "section_id": "x"},
    )
    assert reference == (200, NOT_FOUND_BODY)
    got = await call_tool(
        app_client, keys["FINANCE_KEY"], "get_document_section",
        {"doc_id": doc_id, "section_id": section_id},
    )
    assert got == reference


async def test_a2_timing_similar(slow_client, keys):
    async def timed(args):
        out = []
        for _ in range(20):
            t = time.perf_counter()
            await call_tool(slow_client, keys["FINANCE_KEY"], "get_document_section", args)
            out.append((time.perf_counter() - t) * 1000)
        return statistics.median(out)

    restricted = await timed(ARGS["get_document_section"])
    missing = await timed({"doc_id": "made-up-doc", "section_id": "nothing"})
    assert restricted >= 50 and missing >= 50
    assert abs(restricted - missing) < 30


async def test_list_sources_general(app_client, keys):  # Part F
    _, body = await call_tool(app_client, keys["GENERAL_KEY"], "list_sources", {})
    assert {s["title"] for s in body} == {
        "Code of Conduct",
        "IT Security Handbook",
        "Office Hours and Holiday List 2026",
        "Incident Response Runbook",
        "Employee Handbook 2026",
    }


async def test_every_call_audited_without_secrets(make_app, settings, keys):
    from tests.security.conftest import _client

    log = settings.audit_log_path
    app = make_app()
    calls = 0
    async for c in _client(app):
        for key, tool in (
            (keys["FINANCE_KEY"], "search_knowledge"),
            (keys["FINANCE_KEY"], "get_document_section"),
            (keys["GENERAL_KEY"], "list_sources"),
            (None, "list_sources"),
            ("ska_invalid", "search_knowledge"),
        ):
            await call_tool(c, key, tool, ARGS[tool])
            calls += 1
    raw = log.read_text()
    lines = [json.loads(line) for line in raw.splitlines()]
    assert len(lines) == calls
    assert [r["outcome"] for r in lines] == [
        "ok", "not_found", "ok", "unauthorized", "unauthorized"
    ]
    assert lines[1]["doc_ids"] == [] and lines[1]["query"] == "hr-salary-bands/band-structure"
    for secret in (*keys.values(), "90,000 to 130,000"):
        assert secret not in raw
