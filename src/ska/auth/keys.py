import datetime
import hashlib
import hmac
import os
import secrets
import sqlite3
from pathlib import Path

from ska.access import allowed_teams
from ska.models import Principal

_SCHEMA = """
CREATE TABLE IF NOT EXISTS api_keys (
    key_id TEXT PRIMARY KEY,
    key_hash TEXT UNIQUE,
    team TEXT,
    label TEXT,
    status TEXT CHECK(status IN ('active','revoked')),
    created_at TEXT
)
"""


class KeyStore:
    def __init__(self, db_path: Path, pepper: str) -> None:
        self.db_path = Path(db_path)
        self._pepper = pepper.encode()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as con:
            con.execute(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _hash(self, raw: str) -> str:
        return hmac.new(self._pepper, raw.encode(), hashlib.sha256).hexdigest()

    def create_key(self, team: str, label: str) -> str:
        if not allowed_teams(team):
            raise ValueError(f"unknown team: {team!r}")
        raw = "ska_" + secrets.token_urlsafe(32)
        h = self._hash(raw)
        now = datetime.datetime.now(datetime.UTC).isoformat()
        with self._connect() as con:
            con.execute(
                "INSERT INTO api_keys VALUES (?, ?, ?, ?, 'active', ?)",
                (h[:12], h, team, label, now),
            )
        return raw

    def revoke(self, key_id: str) -> None:
        with self._connect() as con:
            con.execute("UPDATE api_keys SET status='revoked' WHERE key_id=?", (key_id,))

    def authenticate(self, raw: str | None) -> Principal | None:
        if raw is None:
            return None
        raw = raw.strip()
        if not raw:
            return None
        h = self._hash(raw)
        with self._connect() as con:
            row = con.execute(
                "SELECT key_id, key_hash, team, status FROM api_keys WHERE key_hash=?", (h,)
            ).fetchone()
        if row is None or row[3] != "active":
            return None
        if not hmac.compare_digest(row[1], h):
            return None
        return Principal(key_id=row[0], team=row[2])


_SEED = (
    ("HR_KEY", "hr"),
    ("FINANCE_KEY", "finance"),
    ("GENERAL_KEY", "general"),
    ("REVOKED_KEY", "general"),
)


def _read_env(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in path.read_text().splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def seed_test_keys(store: KeyStore, out_path: Path) -> dict[str, str]:
    out_path = Path(out_path)
    if out_path.exists():
        existing = _read_env(out_path)
        names = {n for n, _ in _SEED}
        if (
            set(existing) == names
            and all(store.authenticate(existing[n]) for n in names - {"REVOKED_KEY"})
            and store.authenticate(existing["REVOKED_KEY"]) is None
            and _is_known(store, existing["REVOKED_KEY"])
        ):
            return existing
    with store._connect() as con:  # re-seeding retires every previously seeded key
        con.execute(
            "UPDATE api_keys SET status='revoked' WHERE status='active' AND label IN ("
            + ",".join("?" * len(_SEED))
            + ")",
            [n.lower() for n, _ in _SEED],
        )
    keys: dict[str, str] = {}
    for name, team in _SEED:
        keys[name] = store.create_key(team, name.lower())
    store.revoke(store.authenticate(keys["REVOKED_KEY"]).key_id)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("".join(f"{k}={v}\n" for k, v in keys.items()))
    os.chmod(out_path, 0o600)
    return keys


def _is_known(store: KeyStore, raw: str) -> bool:
    with store._connect() as con:
        return (
            con.execute("SELECT 1 FROM api_keys WHERE key_hash=?", (store._hash(raw),)).fetchone()
            is not None
        )
