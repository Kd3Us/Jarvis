"""A saved analysis never carries a human decision: a human must decide again after loading.

The file is plain JSON: anyone can write « approuvée » in it. Loading puts every
approved or rejected action back « en attente », without its old result.
"""

import json

import pytest
from agents.agent import approve, reject
from agents.loop import STATUS_APPROVED, STATUS_PENDING, STATUS_REJECTED
from agents.saved_analysis import dumps_analysis, loads_analysis
from analysis_view import report_available
from test_saved_analysis import successful_analysis


def edited(text: str, status: str, result=None) -> str:
    data = json.loads(text)
    for item in data["pending"]:
        item["status"] = status
        item["result"] = result
    return json.dumps(data, ensure_ascii=False)


@pytest.mark.security
@pytest.mark.parametrize("status", [STATUS_APPROVED, STATUS_REJECTED])
def test_an_edited_decision_goes_back_to_pending_on_load(status):
    result, specs = successful_analysis([])
    loaded = loads_analysis(edited(dumps_analysis(result), status, result="ancien résultat"), specialists=specs)
    assert [p.status for p in loaded.pending] == [STATUS_PENDING]
    assert loaded.pending[0].result is None
    assert report_available(loaded) is False


@pytest.mark.security
@pytest.mark.parametrize("decide", [approve, reject])
def test_a_decision_taken_before_saving_is_not_kept(decide):
    exports: list[str] = []
    result, specs = successful_analysis(exports)
    decide(result.state, 0)
    loaded = loads_analysis(dumps_analysis(result), specialists=specs)
    assert loaded.pending[0].status == STATUS_PENDING
    assert report_available(loaded) is False


@pytest.mark.integration
def test_a_human_can_decide_again_after_loading():
    exports: list[str] = []
    result, specs = successful_analysis(exports)
    approve(result.state, 0)
    loaded = loads_analysis(dumps_analysis(result), specialists=specs)
    approve(loaded.state, 0)
    assert loaded.pending[0].status == STATUS_APPROVED
    assert report_available(loaded) is True
    assert exports == ["pdf", "pdf"]
