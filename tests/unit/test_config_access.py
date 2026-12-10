import pytest
from pydantic import ValidationError

from ska.access import allowed_teams
from ska.config import Settings
from ska.constants import NOT_FOUND_BODY, REFUSAL_TEXT, UNAUTHORIZED_BODY
from ska.models import Chunk


def test_allowed_teams_map():
    assert allowed_teams("hr") == {"hr", "all"}
    assert allowed_teams("finance") == {"finance", "all"}
    assert allowed_teams("general") == {"all"}
    assert allowed_teams("HR") == frozenset()  # case-sensitive, fail closed
    assert allowed_teams("unknown") == frozenset()


def test_settings_require_pepper(monkeypatch):
    monkeypatch.delenv("SKA_KEY_PEPPER", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_constants_exact():
    assert REFUSAL_TEXT == "I don't know. I couldn't find that in the documents available to you."
    assert NOT_FOUND_BODY == {
        "error": "not_found",
        "message": "No matching document section was found.",
    }
    assert UNAUTHORIZED_BODY == {
        "error": "unauthorized",
        "message": "A valid API key is required.",
    }


def test_chunk_embed_text():
    c = Chunk(
        chunk_id="d@1#5.3", doc_id="d", title="Employee Handbook 2026", team="all",
        date="2026-01-10", version="4.0", status="current", is_latest=True,
        section_id="5.3", section_title="5.3 Working from Another Location",
        chapter="5. Remote and Hybrid Working", text="Body",
    )
    assert c.embed_text == (
        "Employee Handbook 2026 > 5. Remote and Hybrid Working > "
        "5.3 Working from Another Location\nBody"
    )
