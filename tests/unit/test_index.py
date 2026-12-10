from ska.access import allowed_teams
from tests.fakes import FakeEmbedder


def test_filter_excludes_other_teams(index):
    teams = allowed_teams("finance")
    assert {c.team for c in index.chunks(teams)} == {"finance", "all"}


def test_superseded_never_returned(index):
    hr = allowed_teams("hr")
    leave = [c for c in index.chunks(hr) if c.doc_id == "hr-leave-policy"]
    assert leave and all(c.version == "2.0" for c in leave)


def test_get_respects_team(index):
    assert index.get("hr-salary-bands", "band-structure", allowed_teams("hr")) is not None
    assert index.get("hr-salary-bands", "band-structure", allowed_teams("finance")) is None


def test_empty_teams_returns_nothing(index):
    assert index.chunks(frozenset()) == []
    assert index.get("hr-salary-bands", "band-structure", frozenset()) is None
    assert index.dense_search(FakeEmbedder().embed_query("salary"), frozenset(), 5) == []


def test_dense_search_filters_and_ranks(index):
    q = FakeEmbedder().embed_query("salary bands bonus")
    hits = index.dense_search(q, allowed_teams("general"), 5)
    assert hits and all(c.team == "all" and c.is_latest for c, _ in hits)
    hr_hits = index.dense_search(q, allowed_teams("hr"), 3)
    assert hr_hits[0][0].doc_id == "hr-salary-bands"
    assert hr_hits[0][1] >= hr_hits[-1][1]
