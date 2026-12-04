"""Invariant I7: Every call is evaluated against every active policy."""
import pytest
from src.core.policy_dsl import load_policies
from src.pipeline.orchestrator import CascadeOrchestrator
from src.pipeline.loader import load_calls
from src.core.invariants import check_I7_policy_coverage


@pytest.mark.invariant
def test_I7_full_coverage():
    registry = load_policies("data/policy_taxonomy.yaml")
    orch = CascadeOrchestrator(registry)
    calls = load_calls("data/sample_calls.jsonl")
    verdicts = [orch.evaluate(c) for c in calls]
    res = check_I7_policy_coverage(verdicts, expected_policy_count=len(registry.policies))
    assert res.passed, res.detail