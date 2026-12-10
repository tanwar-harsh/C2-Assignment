import re
import sqlite3
from pathlib import Path

import pytest

from ska.auth.keys import KeyStore, seed_test_keys
from ska.models import Principal


@pytest.fixture
def store(tmp_path):
    return KeyStore(tmp_path / "keys.sqlite", "pepper")


def test_roundtrip_and_hash_only(store):
    raw = store.create_key("finance", "t")
    p = store.authenticate(raw)
    assert p == Principal(key_id=p.key_id, team="finance")
    assert re.fullmatch(r"[0-9a-f]{12}", p.key_id)
    assert raw.startswith("ska_")
    assert raw not in Path(store.db_path).read_bytes().decode("latin-1")


def test_revoked_and_unknown_and_missing(store):
    raw = store.create_key("hr", "t")
    p = store.authenticate(raw)
    store.revoke(p.key_id)
    assert store.authenticate(raw) is None
    assert store.authenticate("ska_nope") is None
    assert store.authenticate(None) is None
    assert store.authenticate("") is None
    assert store.authenticate("   ") is None


def test_header_value_variants(store):
    raw = store.create_key("hr", "t")
    assert store.authenticate(f"  {raw}  ") is not None
    assert store.authenticate(f"Bearer {raw}") is None


def test_rejects_unknown_team(store):
    with pytest.raises(ValueError):
        store.create_key("marketing", "t")


def test_status_check_constraint(store):
    with sqlite3.connect(store.db_path) as con, pytest.raises(sqlite3.IntegrityError):
        con.execute(
            "INSERT INTO api_keys VALUES ('a','b','hr','l','bogus','now')"
        )


def test_seed_creates_four_and_is_idempotent(store, tmp_path):
    out = tmp_path / "sub" / "keys.env"
    first = seed_test_keys(store, out)
    assert set(first) == {"HR_KEY", "FINANCE_KEY", "GENERAL_KEY", "REVOKED_KEY"}
    assert store.authenticate(first["HR_KEY"]).team == "hr"
    assert store.authenticate(first["GENERAL_KEY"]).team == "general"
    assert store.authenticate(first["REVOKED_KEY"]) is None
    assert seed_test_keys(store, out) == first
    assert oct(out.stat().st_mode)[-3:] == "600"
    assert "HR_KEY=" + first["HR_KEY"] in out.read_text().splitlines()


def test_seed_regenerates_when_keys_stale(tmp_path):
    out = tmp_path / "keys.env"
    first = seed_test_keys(KeyStore(tmp_path / "a.sqlite", "p"), out)
    second = seed_test_keys(KeyStore(tmp_path / "b.sqlite", "p"), out)
    assert second != first
