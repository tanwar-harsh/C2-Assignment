from pathlib import Path

from ska.ingestion.chunker import chunk_document
from ska.ingestion.loader import latest_versions, load_documents

CORPUS = Path("data/corpus")


def test_salary_bands_sections():
    docs = {d.meta.doc_id: d for d in load_documents(CORPUS)}
    latest = latest_versions(list(docs.values()))
    ids = [c.section_id for c in chunk_document(docs["hr-salary-bands"], latest)]
    assert ids == ["band-structure", "annual-bonus", "salary-reviews", "confidentiality"]


def test_leave_v1_chunks_not_latest():
    docs = load_documents(CORPUS)
    latest = latest_versions(docs)
    v1 = next(d for d in docs if d.path.name == "hr_leave_policy_v1.md")
    chunks = chunk_document(v1, latest)
    assert chunks and all(not c.is_latest for c in chunks)
    assert chunks[0].chunk_id.startswith("hr-leave-policy@1.")


def test_handbook_section_strategy():
    docs = load_documents(CORPUS)
    latest = latest_versions(docs)
    hb = next(d for d in docs if d.meta.doc_id == "all-employee-handbook")
    chunks = {c.section_id: c for c in chunk_document(hb, latest, "section")}
    assert len([s for s in chunks if "." in s]) == 196
    c = chunks["5.3"]
    assert c.chapter == "5. Remote and Hybrid Working"
    assert c.section_title == "5.3 Working from Another Location"
    assert "20 working days" in c.text


def test_handbook_chapter_strategy():
    docs = load_documents(CORPUS)
    latest = latest_versions(docs)
    hb = next(d for d in docs if d.meta.doc_id == "all-employee-handbook")
    chunks = chunk_document(hb, latest, "chapter")
    assert [c.section_id for c in chunks] == [str(i) for i in range(1, 28)]
    assert all(c.chapter is None for c in chunks)
