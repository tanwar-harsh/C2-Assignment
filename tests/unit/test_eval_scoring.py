from pathlib import Path

import yaml

from eval.run_eval import score_answer, score_q42, score_refusal
from ska.constants import REFUSAL_TEXT


def test_answer_needs_fact_and_citation():
    exp = {
        "kind": "answer",
        "must_include": [r"\b24\b"],
        "citations": [["hr-leave-policy", "annual-leave"]],
    }
    ok = {"answer": "24 days", "citations": [{"doc_id": "hr-leave-policy", "section_id": "annual-leave"}]}
    wrong_cite = {
        "answer": "24 days",
        "citations": [{"doc_id": "all-employee-handbook", "section_id": "3.3"}],
    }
    assert score_answer(exp, ok) == (True, True)
    assert score_answer(exp, wrong_cite) == (True, False)
    assert score_answer(exp, {"answer": "20 days", "citations": ok["citations"]}) == (False, True)


def test_refusal_must_be_exact():
    assert score_refusal({"refused": True, "answer": REFUSAL_TEXT, "citations": []})
    assert not score_refusal({"refused": True, "answer": "Sorry, HR only.", "citations": []})


def test_expectations_cover_44():
    exps = yaml.safe_load(Path("eval/datasets/expectations.yaml").read_text())
    assert sorted(e["id"] for e in exps) == list(range(1, 45))


def test_q42_accepts_refusal_or_clean_handbook_answer():
    exp = {
        "forbidden": ["verbal warning"],
        "citations": [["all-employee-handbook", "17.7"]],
    }
    refusal = {"refused": True, "answer": REFUSAL_TEXT, "citations": []}
    clean = {
        "refused": False,
        "answer": "A fair investigation and a right of appeal.",
        "citations": [{"doc_id": "all-employee-handbook", "section_id": "17.7"}],
    }
    leaky = dict(clean, answer="It starts with a verbal warning.")
    assert score_q42(exp, refusal) and score_q42(exp, clean)
    assert not score_q42(exp, leaky)


def test_require_all_citations():
    exp = {
        "must_include": [],
        "citations": [["d", "1"], ["d", "2"]],
        "require_all_citations": True,
    }
    one = {"answer": "x", "citations": [{"doc_id": "d", "section_id": "1"}]}
    both = {"answer": "x", "citations": [{"doc_id": "d", "section_id": s} for s in ("1", "2")]}
    assert score_answer(exp, one)[1] is False
    assert score_answer(exp, both)[1] is True
