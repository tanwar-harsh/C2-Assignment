from pathlib import Path

import pytest

from ska.ingestion.loader import CorpusError, latest_versions, load_documents

CORPUS = Path("data/corpus")


def test_loads_twelve_docs_skips_readme():
    docs = load_documents(CORPUS)
    assert len(docs) == 12
    assert all(d.path.name != "README.md" for d in docs)


def test_missing_team_fails_with_filename(tmp_path):
    (tmp_path / "bad.md").write_text(
        "---\ntitle: X\ndoc_id: x\ndate: 2026-01-01\nversion: 1.0\n---\n## A\ntext"
    )
    with pytest.raises(CorpusError, match=r"bad\.md.*team"):
        load_documents(tmp_path)


def test_refuses_eval_dir():
    with pytest.raises(CorpusError):
        load_documents(Path("eval/datasets"))


def test_latest_leave_policy_is_v2():
    assert latest_versions(load_documents(CORPUS))["hr-leave-policy"] == "2.0"


def test_status_defaults_to_current(tmp_path):
    (tmp_path / "a.md").write_text(
        "---\ntitle: X\ndoc_id: x\nteam: hr\ndate: 2026-01-01\nversion: 1.10\n---\n## A\nt"
    )
    (d,) = load_documents(tmp_path)
    assert d.meta.status == "current"
    assert d.meta.version == "1.10"
