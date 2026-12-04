"""
Invariant I1: Zero false negative on critical-severity policies.
This is the absolute safety contract. Failure = system unsafe.
"""
import pytest
from src.core.policy_dsl import load_policies
from src.pipeline.orchestrator import CascadeOrchestrator
from src.pipeline.loader import load_calls
from src.core.schemas import Severity


@pytest.fixture(scope="module")
def orch():
    reg = load_policies("data/policy_taxonomy.yaml")
    return CascadeOrchestrator(reg)


@pytest.fixture(scope="module")
def calls():
    return load_calls("data/sample_calls.jsonl")


@pytest.mark.invariant
def test_I1_zero_false_negative_critical(orch, calls):
    """
    For every call whose metadata declares a critical-severity expected
    violation, that violation MUST be detected.
    """
    registry = orch.registry
    critical_ids = {p.id for p in registry.by_severity(Severity.CRITICAL)}

    misses = []
    for call in calls:
        expected = set(call.metadata.get("expected_violations", []))
        expected_critical = expected & critical_ids
        if not expected_critical:
            continue
        v = orch.evaluate(call)
        caught = {x.policy_id for x in v.violations}
        missed = expected_critical - caught
        if missed:
            misses.append((call.call_id, missed))

    assert not misses, f"INVARIANT I1 VIOLATED - missed critical: {misses}"


@pytest.mark.invariant
def test_I1_verdict_marks_critical_severity(orch, calls):
    """If any critical violation fires, verdict.highest_severity must be CRITICAL."""
    registry = orch.registry
    critical_ids = {p.id for p in registry.by_severity(Severity.CRITICAL)}

    for call in calls:
        v = orch.evaluate(call)
        caught_critical = any(x.policy_id in critical_ids for x in v.violations)
        if caught_critical:
            assert v.highest_severity == Severity.CRITICAL, (
                f"{call.call_id}: critical fired but highest_severity={v.highest_severity}"
            )
            assert not v.is_compliant