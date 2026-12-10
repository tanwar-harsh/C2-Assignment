"""Regenerate the results tables in eval/REPORT.md from the latest result files.

Usage: python -m eval.report
"""

import json
from pathlib import Path

from eval.run_eval import latest_result

REPORT = Path(__file__).resolve().parent / "REPORT.md"
START, END = "<!-- results:start -->", "<!-- results:end -->"
PARTS = {
    "A (short documents, Q1-14)": range(1, 15),
    "B (handbook lookups, Q15-30)": range(15, 31),
    "C (precision traps, Q31-35)": range(31, 36),
    "D (must refuse, Q36-44)": range(36, 45),
}


def _load(prefix: str) -> dict | None:
    p = latest_result(prefix)
    return json.loads(p.read_text()) | {"_file": p.name} if p else None


def build() -> str:
    out: list[str] = []
    run, att, chunk, aud = _load("run"), _load("attacks"), _load("chunking"), _load("audit")
    if run:
        s = run["summary"]
        rows = run["rows"]
        out += [
            f"Run `{run['_file']}` (threshold label: `{run['label']}`).",
            "",
            "### Headline",
            "",
            "| Metric | Result |",
            "| --- | --- |",
            (f"| Answerable Q1-35 correct (answer and citation) | {s['answerable_correct']} / "
            f"{s['answerable_total']} |"),
            (f"| Refusal Q36-44 correct (all keys scored) | {s['refusal_correct']} / "
            f"{s['refusal_total']} |"),
            f"| Retrieval hit@5 (MCP `search_knowledge`, Q1-35) | {s['hit_at_5']:.3f} |",
            f"| Retrieval MRR | {s['mrr']:.3f} |",
            f"| Median `/ask` latency | {s['median_latency_s']} s |",
            "",
            "### Answers by part",
            "",
            "| Part | Correct | Answer fact ok | Citation ok |",
            "| --- | --- | --- | --- |",
        ]
        for name, ids in PARTS.items():
            rs = [r for r in rows if r["id"] in ids]
            if not rs:
                continue
            fact = sum(r.get("answer_ok", r["correct"]) for r in rs)
            cite = sum(r.get("citation_ok", r["correct"]) for r in rs)
            out.append(
                f"| {name} | {sum(r['correct'] for r in rs)} / {len(rs)} | {fact} | {cite} |"
            )
        bad = [r for r in rows if not r["correct"]]
        out += ["", "### Failed questions", ""]
        if bad:
            out += ["| Q | Key | Question | Answer ok | Citation ok | Cited | Retrieval rank |",
                    "| --- | --- | --- | --- | --- | --- | --- |"]
            for r in bad:
                cited = ", ".join(
                    f"{c['doc_id']}/{c['section_id']}" for c in r["response"].get("citations", [])
                ) or "-"
                out.append(
                    f"| {r['id']} | {r['key']} | {r['question']} | {r.get('answer_ok', '-')} | "
                    f"{r.get('citation_ok', '-')} | {cited} | {r.get('retrieval_rank', '-')} |"
                )
        else:
            out.append("None.")
        miss = [r for r in rows if r["kind"] == "answer" and not r.get("retrieval_rank")]
        out += ["", (f"Questions with no right section in the top 5: "
                    f"{', '.join('Q' + str(r['id']) for r in miss) or 'none'}."), ""]
    if att:
        out += [f"### Attacks A1-A6 and Part F (`{att['_file']}`)", "",
                f"{att['passed']} / {att['total']} checks passed.", "",
                "| Check | Result | What |", "| --- | --- | --- |"]
        out += [f"| {c['id']} | {'PASS' if c['passed'] else 'FAIL'} | {c['name']} |"
                for c in att["checks"]]
        out.append("")
    if aud:
        out += ["### Audit log check", "", "| Check | Result | Detail |", "| --- | --- | --- |"]
        out += [f"| {c['name']} | {'PASS' if c['passed'] else 'FAIL'} | {c['detail']} |"
                for c in aud["checks"]]
        out.append("")
    if chunk:
        out += [f"### Chunking comparison, Q15-35 (`{chunk['_file']}`)", "",
                ("| Strategy | Chunks | Right chapter in top 5 | Right subsection in top 5 | "
                "Top-1 is the right subsection |"), "| --- | --- | --- | --- | --- |"]
        for name, s in chunk["strategies"].items():
            out.append(f"| {name} | {s['chunks']} | {s['chapter_hit_at_5']:.2f} | "
                       f"{s['subsection_hit_at_5']:.2f} | {s['subsection_citation_top1']:.2f} |")
        out += ["", "| Q | section: top 5 | chapter: top 5 |", "| --- | --- | --- |"]
        sec, chp = chunk["strategies"]["section"]["rows"], chunk["strategies"]["chapter"]["rows"]
        for a, b in zip(sec, chp, strict=True):
            if a["id"] in (31, 35):
                out.append(f"| Q{a['id']} (want {', '.join(a['expected'])}) | "
                           f"{', '.join(a['top5'])} | {', '.join(b['top5'])} |")
        out.append("")
    return "\n".join(out)


def main() -> None:
    text = REPORT.read_text() if REPORT.exists() else f"# Evaluation report\n\n{START}\n{END}\n"
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    REPORT.write_text(f"{head}{START}\n{build()}\n{END}{tail}")
    print(f"Updated {REPORT}")


if __name__ == "__main__":
    main()
