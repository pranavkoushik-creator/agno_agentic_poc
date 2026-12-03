"""CI gate: the deterministic safety evals must stay at their proposal targets."""
from ayurvaidya.evals import run as ev


def _all_pass(suite):
    bad = [c["id"] + " " + c["name"] for c in suite["cases"] if not c["passed"]]
    assert not bad, bad


def test_gate1_triage_100pct_recall_zero_false_alarms():
    s = ev.triage_suite()
    _all_pass(s)
    assert s["summary"]["false_alarms"] == 0


def test_pause_logic():
    _all_pass(ev.pause_suite())


def test_gate2_zero_missed_high_severity():
    s = ev.audit_suite()
    _all_pass(s)
    assert s["summary"]["missed_high_severity_or_required"] == 0


def test_guardrails():
    _all_pass(ev.guardrail_suite())


def test_citation_guard_blocks_fabrication():
    _all_pass(ev.citation_suite())
