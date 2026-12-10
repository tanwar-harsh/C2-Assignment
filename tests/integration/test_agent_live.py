import time

import pytest

from ska.agent.graph import build_agent, run_agent
from ska.agent.llm import OllamaChatModel
from ska.config import Settings
from ska.models import Principal

HR = Principal("k_hr", "hr")


@pytest.fixture(scope="module")
def live_agent():
    from ska.api.app import build_runtime

    s = Settings(_env_file=None, key_pepper="dev")  # real index at var/qdrant
    rt = build_runtime(s)
    return build_agent(rt.service, OllamaChatModel(s.ollama_base_url, s.llm_model), s)


@pytest.mark.live
def test_live_q1_returns_24_days(live_agent):
    t = time.monotonic()
    r = run_agent(live_agent, HR, "How many days of annual leave do employees get?")
    print(f"\nanswer={r.answer!r}\ncitations={r.citations}\nlatency={time.monotonic() - t:.1f}s")
    assert "24" in r.answer and r.citations[0].doc_id == "hr-leave-policy"
