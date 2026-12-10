import json
from concurrent.futures import ThreadPoolExecutor

from ska.audit.logger import AuditEvent, AuditLogger


def test_writes_one_line_with_fields(tmp_path):
    log = AuditLogger(tmp_path / "sub" / "a.jsonl")
    log.log(
        AuditEvent(
            request_id="r1", interface="api", tool="ask", query="q",
            outcome="refused", key_id="abc123def456", team="finance",
        )
    )
    lines = (tmp_path / "sub" / "a.jsonl").read_text().splitlines()
    assert len(lines) == 1
    rec = json.loads(lines[0])
    assert {"ts", "request_id", "interface", "tool", "query", "outcome", "key_id", "team",
            "doc_ids", "latency_ms"} <= rec.keys()
    assert rec["ts"].endswith("+00:00") and rec["doc_ids"] == []


def test_query_truncated(tmp_path):
    log = AuditLogger(tmp_path / "a.jsonl")
    log.log(AuditEvent(request_id="r", interface="api", tool="ask", query="x" * 5000,
                       outcome="answered"))
    assert len(json.loads((tmp_path / "a.jsonl").read_text())["query"]) == 1000


def test_concurrent_writes_not_interleaved(tmp_path):
    log = AuditLogger(tmp_path / "a.jsonl")
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda i: log.log(AuditEvent(request_id=str(i), interface="mcp",
             tool="list_sources", query=None, outcome="ok")), range(200)))
    lines = (tmp_path / "a.jsonl").read_text().splitlines()
    assert len(lines) == 200 and all(json.loads(x) for x in lines)
    assert {json.loads(x)["request_id"] for x in lines} == {str(i) for i in range(200)}
