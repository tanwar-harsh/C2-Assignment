import json

import httpx
import pytest

pytestmark = pytest.mark.anyio


def _events(settings):
    return [json.loads(line) for line in settings.audit_log_path.read_text().splitlines()]


async def test_mcp_tool_exception_audited(make_app, keys, settings):
    app = make_app()

    def boom(*a, **k):
        raise RuntimeError("qdrant down")

    app.state.service.search = boom
    async with app.router.lifespan_context(app):
        t = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=t, base_url="http://localhost") as c:
            resp = await c.post(
                "/mcp/",
                headers={
                    "Accept": "application/json, text/event-stream",
                    "Content-Type": "application/json",
                    "X-API-Key": keys["GENERAL_KEY"],
                },
                content=json.dumps(
                    {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                     "params": {"name": "search_knowledge", "arguments": {"query": "x"}}}
                ),
            )
    assert resp.status_code == 200
    ev = _events(settings)[-1]
    assert ev["tool"] == "search_knowledge" and ev["outcome"] == "error"
