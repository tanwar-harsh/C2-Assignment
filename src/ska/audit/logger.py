import dataclasses
import datetime
import json
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

_MAX_QUERY = 1000


@dataclass(frozen=True)
class AuditEvent:
    request_id: str
    interface: Literal["api", "mcp"]
    tool: str
    query: str | None
    outcome: Literal["answered", "refused", "not_found", "ok", "unauthorized", "error"]
    key_id: str | None = None
    team: str | None = None
    doc_ids: list[str] = field(default_factory=list)
    latency_ms: int = 0


class AuditLogger:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()

    def log(self, event: AuditEvent) -> None:
        rec = {"ts": datetime.datetime.now(datetime.UTC).isoformat(), **dataclasses.asdict(event)}
        if rec["query"] is not None:
            rec["query"] = rec["query"][:_MAX_QUERY]
        line = json.dumps(rec) + "\n"
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line)
