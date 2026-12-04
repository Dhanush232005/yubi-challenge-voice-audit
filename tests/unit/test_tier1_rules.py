"""Unit tests for Tier 1 rule engine."""
import pytest
from pathlib import Path
from src.core.policy_dsl import load_policies
from src.core.schemas import Call, Turn, Speaker
from src.validators.tier1_rules import Tier1RuleEngine, _luhn_valid
from datetime import datetime, timezone


@pytest.fixture(scope="module")
def registry():
    return load_policies(Path("data/policy_taxonomy.yaml"))


@pytest.fixture
def engine(registry):
    return Tier1RuleEngine(registry)


def _mk_call(text: str, speaker=Speaker.AGENT, call_id="T") -> Call:
    return Call(
        call_id=call_id,
        agent_id="A",
        customer_id="C",
        started_at=datetime.now(timezone.utc),
        duration_ms=10_000,
        turns=[Turn(speaker=speaker, text=text, start_ms=0, end_ms=5000)],
    )


def test_luhn_valid_known_number():
    assert _luhn_valid("4532015112830366")


def test_luhn_invalid():
    assert not _luhn_valid("1234567890123456")


def test_detects_credit_card(engine):
    v = engine.evaluate(_mk_call("my card is 4532015112830366"))
    ids = [x.policy_id for x in v]
    assert "PII_001" in ids


def test_rejects_non_luhn_number(engine):
    v = engine.evaluate(_mk_call("ref number is 1234567890123456"))
    assert "PII_001" not in [x.policy_id for x in v]


def test_detects_aadhaar(engine):
    v = engine.evaluate(_mk_call("Aadhaar is 1234 5678 9012"))
    assert "PII_002" in [x.policy_id for x in v]


def test_profanity_wordlist(engine):
    v = engine.evaluate(_mk_call("you are stupid"))
    assert "PROF_001" in [x.policy_id for x in v]


def test_profanity_only_for_agent(engine):
    v = engine.evaluate(_mk_call("you are stupid", speaker=Speaker.CUSTOMER))
    assert "PROF_001" not in [x.policy_id for x in v]


def test_absence_disclosure_missing(engine):
    v = engine.evaluate(_mk_call("Hello, how are you today?"))
    assert "CONSENT_001" in [x.policy_id for x in v]


def test_absence_disclosure_present(engine):
    v = engine.evaluate(_mk_call("Hi, this call is being recorded for quality."))
    assert "CONSENT_001" not in [x.policy_id for x in v]


def test_determinism(engine):
    call = _mk_call("my card is 4532015112830366 and i am stupid")
    r1 = engine.evaluate(call)
    r2 = engine.evaluate(call)
    assert [v.policy_id for v in r1] == [v.policy_id for v in r2]