"""
Property-based tests using Hypothesis.
These verify INVARIANTS hold over large randomly-generated input spaces,
not just hand-crafted examples. This is key for catching edge cases.
"""
import pytest
from datetime import datetime, timezone
from hypothesis import given, strategies as st, settings, HealthCheck
from src.core.policy_dsl import load_policies
from src.core.schemas import Call, Turn, Speaker
from src.pipeline.orchestrator import CascadeOrchestrator


_registry = load_policies("data/policy_taxonomy.yaml")
_orch = CascadeOrchestrator(_registry)


text_strategy = st.text(
    alphabet=st.characters(min_codepoint=32, max_codepoint=126, blacklist_characters='"\\'),
    min_size=1,
    max_size=200,
)


def _mk_call(text: str, call_id: str) -> Call:
    return Call(
        call_id=call_id,
        agent_id="A",
        customer_id="C",
        started_at=datetime.now(timezone.utc),
        duration_ms=10000,
        turns=[Turn(speaker=Speaker.AGENT, text=text, start_ms=0, end_ms=5000)],
    )


@pytest.mark.adversarial
@given(text=text_strategy)
@settings(max_examples=100, deadline=None,
          suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_property_never_crashes(text):
    """System must not raise on arbitrary input."""
    call = _mk_call(text, "PROP")
    v = _orch.evaluate(call)
    assert v.call_id == "PROP"


@pytest.mark.adversarial
@given(text=text_strategy)
@settings(max_examples=50, deadline=None,
          suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_property_determinism(text):
    """Same input -> same tier1 violations (I4)."""
    call = _mk_call(text, "PROP_DET")
    r1 = _orch.evaluate(call)
    r2 = _orch.evaluate(call)
    t1_a = sorted(x.policy_id for x in r1.violations if x.tier_detected == 1)
    t1_b = sorted(x.policy_id for x in r2.violations if x.tier_detected == 1)
    assert t1_a == t1_b


@pytest.mark.adversarial
@given(text=text_strategy)
@settings(max_examples=50, deadline=None,
          suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_property_confidence_bounded(text):
    """All confidences must be in [0, 1]."""
    call = _mk_call(text, "PROP_CONF")
    v = _orch.evaluate(call)
    for x in v.violations:
        assert 0.0 <= x.confidence <= 1.0


@pytest.mark.adversarial
@given(text=text_strategy)
@settings(max_examples=50, deadline=None,
          suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_property_latency_bounded(text):
    """Any single-turn call must complete under 500ms budget."""
    call = _mk_call(text, "PROP_LAT")
    v = _orch.evaluate(call)
    assert v.latency_ms < 500.0, f"Latency exceeded: {v.latency_ms}ms"