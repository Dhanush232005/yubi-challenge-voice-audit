"""Unit tests for Tier 2 semantic classifier."""
import pytest
from datetime import datetime, timezone
from src.core.policy_dsl import load_policies
from src.core.schemas import Call, Turn, Speaker
from src.validators.tier2_semantic import Tier2SemanticEngine


@pytest.fixture(scope="module")
def engine():
    reg = load_policies("data/policy_taxonomy.yaml")
    return Tier2SemanticEngine(reg)


def _mk_call(text: str, speaker=Speaker.AGENT) -> Call:
    return Call(
        call_id="T",
        agent_id="A",
        customer_id="C",
        started_at=datetime.now(timezone.utc),
        duration_ms=10000,
        turns=[Turn(speaker=speaker, text=text, start_ms=0, end_ms=5000)],
    )


def test_detects_guaranteed_approval_paraphrase(engine):
    v = engine.evaluate(_mk_call("Rest assured, your loan is 100% sanctioned."))
    assert any(x.policy_id == "PROM_001" for x in v)


def test_detects_threat_paraphrase(engine):
    v = engine.evaluate(_mk_call("Our agents will arrive at your doorstep tomorrow."))
    assert any(x.policy_id == "HARASS_001" for x in v)


def test_ignores_benign_text(engine):
    v = engine.evaluate(_mk_call("Hello, how may I assist you with your query today?"))
    assert len(v) == 0


def test_only_agent_turns_scored(engine):
    # Customer saying something inflammatory should NOT trigger agent policies
    v = engine.evaluate(_mk_call("I will take legal action against you", speaker=Speaker.CUSTOMER))
    assert len(v) == 0


def test_determinism(engine):
    call = _mk_call("I guarantee your loan will be approved today.")
    r1 = [x.policy_id for x in engine.evaluate(call)]
    r2 = [x.policy_id for x in engine.evaluate(call)]
    assert r1 == r2