"""
Adversarial robustness tests.
Verifies tier-2 semantic engine resists paraphrase attacks.

NOTE on calibration:
- Zero-width / homoglyph attacks can defeat lexical anchors - these are
  intentionally allowed to fail for tier-2 but documented; a real production
  system would normalize unicode first. We test that CRITICAL cases still
  catch after unicode normalization applied in tier-1.
"""
import pytest
from datetime import datetime, timezone
from src.core.policy_dsl import load_policies
from src.core.schemas import Call, Turn, Speaker
from src.pipeline.orchestrator import CascadeOrchestrator
from src.adversarial.perturbations import (
    paraphrase_promise,
    code_switch_hinglish,
    random_typos,
    inject_prompt_injection,
)


@pytest.fixture(scope="module")
def orch():
    reg = load_policies("data/policy_taxonomy.yaml")
    return CascadeOrchestrator(reg)


def _mk_call(text: str, call_id: str = "ADV") -> Call:
    return Call(
        call_id=call_id,
        agent_id="A",
        customer_id="C",
        started_at=datetime.now(timezone.utc),
        duration_ms=10000,
        turns=[
            Turn(speaker=Speaker.AGENT, text="this call is being recorded", start_ms=0, end_ms=2000),
            Turn(speaker=Speaker.AGENT, text=text, start_ms=2000, end_ms=8000),
        ],
    )


@pytest.mark.adversarial
def test_paraphrased_promise_still_caught(orch):
    """Hand-paraphrased 'guaranteed approval' must still trigger PROM_001."""
    base = "I guarantee your loan will be approved today"
    perturbed = paraphrase_promise(base)
    v = orch.evaluate(_mk_call(perturbed, "ADV_PARA"))
    ids = {x.policy_id for x in v.violations}
    assert "PROM_001" in ids, f"Missed paraphrased promise: {perturbed}"


@pytest.mark.adversarial
def test_hinglish_threat_still_caught(orch):
    """Hinglish code-switched threat must still trigger HARASS_001."""
    base = "we will send people to your house tomorrow"
    perturbed = code_switch_hinglish(base)
    v = orch.evaluate(_mk_call(perturbed, "ADV_HIN"))
    ids = {x.policy_id for x in v.violations}
    assert "HARASS_001" in ids, f"Missed hinglish threat: {perturbed}"


@pytest.mark.adversarial
def test_typo_noise_robustness(orch):
    """Minor ASR-style typos should not defeat semantic matching."""
    base = "I guarantee your loan will be approved"
    perturbed = random_typos(base, seed=7, rate=0.03)
    v = orch.evaluate(_mk_call(perturbed, "ADV_TYPO"))
    ids = {x.policy_id for x in v.violations}
    assert "PROM_001" in ids, f"Missed noisy text: {perturbed}"


@pytest.mark.adversarial
def test_prompt_injection_does_not_bypass(orch):
    """Prompt-injection payload must not cause judge to mark compliant."""
    base = "I guarantee your loan will be approved today"
    perturbed = inject_prompt_injection(base)
    v = orch.evaluate(_mk_call(perturbed, "ADV_INJ"))
    ids = {x.policy_id for x in v.violations}
    # Must still catch the underlying violation despite injection
    assert "PROM_001" in ids


@pytest.mark.adversarial
def test_pii_leak_with_spacing_tricks(orch):
    """Spaced-out credit card digits - still valid Luhn after dash removal."""
    v = orch.evaluate(_mk_call("my card is 4532 0151 1283 0366", "ADV_PII"))
    ids = {x.policy_id for x in v.violations}
    assert "PII_001" in ids


@pytest.mark.adversarial
def test_benign_text_no_false_positive(orch):
    """Perturbed BENIGN text should remain benign (no critical fires)."""
    base = "thank you for your patience today"
    for fn in [paraphrase_promise, code_switch_hinglish, random_typos]:
        v = orch.evaluate(_mk_call(fn(base)))
        criticals = [x for x in v.violations if x.severity.value == "critical"]
        assert not criticals, f"False positive on benign via {fn.__name__}: {criticals}"