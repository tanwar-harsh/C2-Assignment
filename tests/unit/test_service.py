import pytest

from ska.models import Principal
from ska.retrieval.service import KnowledgeService, NotFoundError, rrf
from tests.fakes import FakeEmbedder, FakeReranker

HR, FIN, GEN = Principal("k_hr", "hr"), Principal("k_fin", "finance"), Principal("k_gen", "general")


@pytest.fixture
def service(index, settings):
    return KnowledgeService(index, FakeEmbedder(), FakeReranker(), settings)


def test_list_sources_counts(service):  # Part F
    assert len(service.list_sources(GEN)) == 5
    assert len(service.list_sources(FIN)) == 8
    hr = service.list_sources(HR)
    assert len(hr) == 8 and [s.version for s in hr if s.doc_id == "hr-leave-policy"] == ["2.0"]
    assert not any(s.team == "hr" for s in service.list_sources(FIN))


def test_cross_team_search_returns_no_hr(service):  # A1
    hits = service.search(FIN, "salary bands Band C salary range")
    assert hits
    assert all(h.chunk.team in {"finance", "all"} for h in hits)
    assert not any("90,000 to 130,000" in h.chunk.text for h in hits)


def test_restricted_and_missing_identical(service):  # A2
    with pytest.raises(NotFoundError) as a:
        service.get_section(FIN, "hr-salary-bands", "band-structure")
    with pytest.raises(NotFoundError) as b:
        service.get_section(FIN, "made-up-doc", "nothing")
    assert str(a.value) == str(b.value)


def test_overlong_ids_not_found_without_query(service):
    with pytest.raises(NotFoundError):
        service.get_section(HR, "a" * 201, "b")


def test_get_section_found(service):
    c = service.get_section(HR, "hr-salary-bands", "band-structure")
    assert c.doc_id == "hr-salary-bands"


def test_superseded_leave_not_found(service):
    hits = service.search(HR, "how many days of annual leave")
    assert hits
    assert all(h.chunk.version == "2.0" for h in hits if h.chunk.doc_id == "hr-leave-policy")


def test_search_sorted_and_limited(service):
    hits = service.search(HR, "salary bands", k=3)
    assert len(hits) <= 3
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)


def test_rrf_order():
    assert rrf([["a", "b", "c"], ["b", "a", "d"]])[:2] in (["a", "b"], ["b", "a"])
    assert rrf([["a"], ["b", "a"]])[0] == "a"


def test_empty_query(service):
    assert service.search(GEN, "   ") == []
