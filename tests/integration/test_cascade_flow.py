"""Integration tests: full cascade over the sample dataset."""
import pytest
from src.core.policy_dsl import load_policies
from src.pipeline.orchestrator import CascadeOrchestrator
from src.pipeline.loader import load_calls


@pytest.fixture(scope="module")
def orchestrator():
    reg = load_policies("data/policy_taxonomy.yaml")
    return CascadeOrchestrator(reg)


@pytest.fixture(scope="module")
def calls():
    return load_calls("data/sample_calls.jsonl")


def test_every_call_produces_verdict(orchestrator, calls):
    verdicts = [orchestrator.evaluate(c) for c in calls]
    assert len(verdicts) == len(calls)


def test_expected_violations_detected(orchestrator, calls):
    """Verify ground-truth violations are caught (recall measurement)."""
    misses = []
    for call in calls:
        expected = set(call.metadata.get("expected_violations", []))
        v = orchestrator.evaluate(call)
        actual = {x.policy_id for x in v.violations}
        missing = expected - actual
        if missing:
            misses.append((call.call_id, missing))
    assert not misses, f"Missed violations: {misses}"


def test_clean_calls_are_clean(orchestrator, calls):
    for call in calls:
        if call.metadata.get("expected_violations") == []:
            v = orchestrator.evaluate(call)
            # allow medium/low false positives from semantic tier; critical must not fire
            crit = [x for x in v.violations if x.severity.value == "critical"]
            assert not crit, f"False positive critical on {call.call_id}: {crit}"


def test_ledger_integrity_after_run(orchestrator, calls):
    for c in calls:
        orchestrator.evaluate(c)
    ok, msg = orchestrator.ledger.verify()
    assert ok, msg


def test_tier_path_sanity(orchestrator, calls):
    for c in calls:
        v = orchestrator.evaluate(c)
        # tier_path is ordered and unique-ish; each element ∈ {1,2,3}
        assert all(t in (1, 2, 3) for t in v.tier_path)