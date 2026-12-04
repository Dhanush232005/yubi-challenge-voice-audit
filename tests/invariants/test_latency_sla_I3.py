"""Invariant I3: Latency SLA verification over the sample dataset."""
import pytest
from src.core.policy_dsl import load_policies
from src.pipeline.orchestrator import CascadeOrchestrator
from src.pipeline.loader import load_calls
from src.core.invariants import check_I3_latency_sla


@pytest.mark.invariant
def test_I3_p99_latency_under_bound():
    registry = load_policies("data/policy_taxonomy.yaml")
    orch = CascadeOrchestrator(registry)
    calls = load_calls("data/sample_calls.jsonl")
    # warmup
    for c in calls[:3]:
        orch.evaluate(c)
    verdicts = [orch.evaluate(c) for c in calls]
    # Generous bound for CI/Docker; benchmark reports tighter numbers
    res = check_I3_latency_sla(verdicts, p99_ms_bound=500.0)
    assert res.passed, res.detail