"""Check the audit log against the latest eval runs.

Asserts: one audit line per call made by the run, no raw key from the test keys file, and none
of the sentinel phrases from restricted documents in any line.

Usage: python -m eval.audit_check [--log var/log/audit.jsonl]
"""

import argparse
import json
import sys
from pathlib import Path

from eval.run_eval import RESULTS_DIR, latest_result, load_keys

SENTINELS = [
    "90,000 to 130,000",
    "verbal warning",
    "written warning",
    "final written warning",
    "termination of employment",
    "60 USD",
]


def audit_check(log_path: Path) -> list[tuple[str, bool, str]]:
    lines = [ln for ln in log_path.read_text().splitlines() if ln.strip()]
    records = [json.loads(ln) for ln in lines]
    out: list[tuple[str, bool, str]] = []

    for prefix in ("run", "attacks"):
        res = latest_result(prefix)
        if res is None:
            out.append((f"{prefix}: results file present", False, f"none in {RESULTS_DIR}"))
            continue
        data = json.loads(res.read_text())
        n = sum(1 for r in records if data["started_at"] <= r["ts"] <= data["ended_at"])
        out.append(
            (f"{prefix}: one audit line per call", n == data["calls"],
             f"{res.name}: {data['calls']} calls, {n} audit lines in window")
        )

    raw_keys = list(load_keys().values())
    found = [k[:8] for k in raw_keys if any(k in ln for ln in lines)]
    out.append(("no raw API key in audit log", not found, f"{len(raw_keys)} keys checked"))

    hits = sorted({s for s in SENTINELS for ln in lines if s.lower() in ln.lower()})
    out.append(("no restricted-document sentinel in audit log", not hits,
                f"{len(SENTINELS)} sentinels, found: {hits}"))
    return out


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--log", default="var/log/audit.jsonl")
    results = audit_check(Path(p.parse_args().log))
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}  ({detail})")
    data = [{"name": n, "passed": ok, "detail": d} for n, ok, d in results]
    from eval.run_eval import write_results

    write_results("audit", {"checks": data})
    return 0 if all(ok for _, ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
