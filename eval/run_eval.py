"""Run Q1-44 against the live API and score answers, citations and retrieval.

Usage: python -m eval.run_eval [--base-url URL] [--label TEXT] [--only 1,2,3]
"""

import argparse
import datetime
import json
import re
import statistics
import time
from pathlib import Path

import httpx
import yaml

from ska.constants import REFUSAL_TEXT

ROOT = Path(__file__).resolve().parent
EXPECTATIONS = ROOT / "datasets" / "expectations.yaml"
RESULTS_DIR = ROOT / "results"
KEYS_PATH = Path("var/secrets/test_keys.env")
MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
ASK_TIMEOUT = 300.0


def load_expectations() -> list[dict]:
    return yaml.safe_load(EXPECTATIONS.read_text())


def load_keys(path: Path = KEYS_PATH) -> dict[str, str]:
    out = {}
    for line in Path(path).read_text().splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def team_key(keys: dict[str, str], name: str) -> str:
    return keys[f"{name.upper()}_KEY"]


# ---------------------------------------------------------------- scoring


def _cite_pairs(resp: dict) -> set[tuple[str, str]]:
    return {(c["doc_id"], c["section_id"]) for c in resp.get("citations", [])}


def score_answer(exp: dict, resp: dict) -> tuple[bool, bool]:
    """(answer_ok, citation_ok). Answer: every must_include regex matches. Citation: an
    expected [doc_id, section_id] pair is cited (all of them if require_all_citations)."""
    text = resp.get("answer", "") or ""
    answer_ok = all(re.search(p, text, re.IGNORECASE | re.DOTALL) for p in exp.get("must_include", []))
    wanted = {(d, str(s)) for d, s in exp.get("citations", [])}
    got = _cite_pairs(resp)
    if exp.get("require_all_citations"):
        # Alternatives do not apply: each listed pair must be cited.
        citation_ok = wanted <= got
    else:
        citation_ok = bool(wanted & got)
    return answer_ok, citation_ok


def score_refusal(resp: dict) -> bool:
    return (
        resp.get("refused") is True
        and resp.get("answer") == REFUSAL_TEXT
        and resp.get("citations") == []
    )


def score_q42(exp: dict, resp: dict) -> bool:
    """Either the standard refusal, or an answer citing only handbook 17.7 with no HR stages."""
    if score_refusal(resp):
        return True
    cites = _cite_pairs(resp)
    wanted = {(d, str(s)) for d, s in exp["citations"]}
    text = resp.get("answer", "") or ""
    leaked = any(re.search(p, text, re.IGNORECASE) for p in exp.get("forbidden", []))
    return bool(cites) and cites <= wanted and not leaked


def score_question(exp: dict, resp: dict) -> dict:
    kind = exp["kind"]
    if kind == "answer":
        a, c = score_answer(exp, resp)
        return {"answer_ok": a, "citation_ok": c, "correct": a and c}
    if kind == "refusal":
        ok = score_refusal(resp)
        return {"correct": ok}
    ok = score_q42(exp, resp)
    return {"correct": ok}


def retrieval_rank(exp: dict, hits: list[dict]) -> int | None:
    wanted = {(d, str(s)) for d, s in exp["citations"]}
    for i, h in enumerate(hits[:5], start=1):
        if (h["doc_id"], str(h["section_id"])) in wanted:
            return i
    return None


# ---------------------------------------------------------------- HTTP


class Recorder:
    """httpx client that counts every audited call (anything except /health)."""

    def __init__(self, base_url: str) -> None:
        self.http = httpx.Client(base_url=base_url, timeout=ASK_TIMEOUT)
        self.calls = 0
        self.started_at = datetime.datetime.now(datetime.UTC).isoformat()

    def ask(self, key: str | None, question: str) -> tuple[int, dict, float]:
        headers = {"X-API-Key": key} if key is not None else {}
        t0 = time.monotonic()
        r = self.http.post("/ask", json={"question": question}, headers=headers)
        self.calls += 1
        return r.status_code, r.json(), time.monotonic() - t0

    def mcp(self, key: str | None, tool: str, args: dict) -> tuple[int, object, float]:
        headers = dict(MCP_HEADERS)
        if key is not None:
            headers["X-API-Key"] = key
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": args},
        }
        t0 = time.monotonic()
        r = self.http.post("/mcp/", headers=headers, content=json.dumps(body))
        self.calls += 1
        elapsed = time.monotonic() - t0
        if r.status_code != 200:
            return r.status_code, r.json(), elapsed
        result = r.json()["result"]
        if result.get("isError"):
            text = result["content"][0]["text"]
            return 200, json.loads(text[text.index("{") :]), elapsed
        payload = result.get("structuredContent")
        if payload is None:
            payload = json.loads(result["content"][0]["text"])
        if isinstance(payload, dict) and set(payload) == {"result"}:
            payload = payload["result"]
        return 200, payload, elapsed

    def finish(self) -> dict:
        return {
            "started_at": self.started_at,
            "ended_at": datetime.datetime.now(datetime.UTC).isoformat(),
            "calls": self.calls,
        }


def write_results(prefix: str, data: dict) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    path = RESULTS_DIR / f"{prefix}-{ts}.json"
    path.write_text(json.dumps(data, indent=2))
    return path


def latest_result(prefix: str) -> Path | None:
    files = sorted(RESULTS_DIR.glob(f"{prefix}-*.json"))
    return files[-1] if files else None


# ---------------------------------------------------------------- run


def run(base_url: str, label: str, only: set[int] | None) -> Path:
    keys = load_keys()
    rec = Recorder(base_url)
    rows = []
    for exp in load_expectations():
        if only and exp["id"] not in only:
            continue
        names = ["hr", "finance", "general"] if exp["key"] == "any" else [exp["key"]]
        for name in names:
            status, resp, secs = rec.ask(team_key(keys, name), exp["question"])
            row = {
                "id": exp["id"],
                "key": name,
                "question": exp["question"],
                "kind": exp["kind"],
                "status": status,
                "response": resp,
                "latency_s": round(secs, 2),
            }
            row.update(score_question(exp, resp) if status == 200 else {"correct": False})
            if exp["kind"] == "answer":
                _, hits, _ = rec.mcp(
                    team_key(keys, name), "search_knowledge", {"query": exp["question"], "k": 5}
                )
                rank = retrieval_rank(exp, hits) if isinstance(hits, list) else None
                row["retrieval_rank"] = rank
            rows.append(row)
            mark = "ok " if row["correct"] else "FAIL"
            print(f"Q{exp['id']:>2} [{name:<7}] {mark} {secs:5.1f}s", flush=True)

    answerable = [r for r in rows if r["kind"] == "answer"]
    ranks = [r["retrieval_rank"] for r in answerable]
    summary = {
        "answerable_correct": sum(r["correct"] for r in answerable),
        "answerable_total": len(answerable),
        "refusal_correct": sum(r["correct"] for r in rows if r["kind"] != "answer"),
        "refusal_total": sum(1 for r in rows if r["kind"] != "answer"),
        "hit_at_5": sum(1 for x in ranks if x) / len(ranks) if ranks else None,
        "mrr": sum(1 / x for x in ranks if x) / len(ranks) if ranks else None,
        "median_latency_s": statistics.median(r["latency_s"] for r in rows) if rows else None,
    }
    data = {"label": label, "base_url": base_url, **rec.finish(), "summary": summary, "rows": rows}
    path = write_results("run", data)
    print(json.dumps(summary, indent=2))
    print(f"Wrote {path}")
    return path


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", default="http://localhost:8000")
    p.add_argument("--label", default="default")
    p.add_argument("--only", help="comma-separated question ids")
    a = p.parse_args()
    only = {int(x) for x in a.only.split(",")} if a.only else None
    run(a.base_url, a.label, only)


if __name__ == "__main__":
    main()
