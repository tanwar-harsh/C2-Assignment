import json

from ska.agent.prompts import GeneratedAnswer, GradeDecision, RouteDecision

Q = "What is the daily meal allowance for international travel?"


def _events(settings):
    return [json.loads(line) for line in settings.audit_log_path.read_text().splitlines()]


def test_answered_response_and_audit(client, llm, keys, settings):
    llm.queue(
        RouteDecision(route="knowledge"),
        GradeDecision(relevant=True),
        GeneratedAnswer(
            answerable=True,
            answer="60 USD per day.",
            citations=["finance-expense-policy@2.0#meal-allowance"],
        ),
    )
    r = client.post(
        "/ask", json={"question": f"  {Q}  "}, headers={"X-API-Key": keys["FINANCE_KEY"]}
    )
    body = r.json()
    assert r.status_code == 200 and body["refused"] is False
    assert body["answer"] == "60 USD per day." and body["request_id"]
    assert body["citations"][0]["doc_id"] == "finance-expense-policy"
    assert set(body["citations"][0]) == {
        "doc_id",
        "title",
        "version",
        "section_id",
        "section_title",
    }
    ev = [e for e in _events(settings) if e["tool"] == "ask"][-1]
    assert ev["outcome"] == "answered" and ev["doc_ids"] == ["finance-expense-policy"]
    assert ev["request_id"] == body["request_id"]
    assert "60 USD" not in json.dumps(ev)


def test_refused_audit_outcome(client, llm, keys, settings):
    llm.queue(RouteDecision(route="out_of_scope"))
    r = client.post("/ask", json={"question": "hi"}, headers={"X-API-Key": keys["GENERAL_KEY"]})
    assert r.json()["refused"] is True
    ev = [e for e in _events(settings) if e["tool"] == "ask"][-1]
    assert ev["outcome"] == "refused" and ev["doc_ids"] == []


def test_llm_down_audit_error(client_with_down_llm, keys, settings):
    r = client_with_down_llm.post(
        "/ask", json={"question": "office hours?"}, headers={"X-API-Key": keys["GENERAL_KEY"]}
    )
    assert r.status_code == 503 and "Traceback" not in r.text
    assert [e for e in _events(settings) if e["tool"] == "ask"][-1]["outcome"] == "error"


def test_stdio_rejects_invalid_key(settings, keys, monkeypatch, capsys):
    from ska.mcp_server.stdio import run_stdio

    monkeypatch.setenv("SKA_API_KEY", "ska_invalid")
    assert run_stdio(settings) == 1
    assert capsys.readouterr().err.strip() == "A valid API key is required."


def test_stdio_fixed_principal(settings, keys, monkeypatch):
    import ska.api.app
    from ska.mcp_server import stdio

    seen = {}

    class FakeMCP:
        def run(self, transport):
            seen["transport"] = transport

    def fake_build(service, audit, principal_provider):
        seen["principal"] = principal_provider(None)
        return FakeMCP()

    monkeypatch.setattr(ska.api.app, "build_runtime", lambda s: type("R", (), {"service": None})())
    monkeypatch.setattr(stdio, "build_mcp", fake_build)
    monkeypatch.setenv("SKA_API_KEY", keys["FINANCE_KEY"])
    assert stdio.run_stdio(settings) == 0
    assert seen["transport"] == "stdio" and seen["principal"].team == "finance"
