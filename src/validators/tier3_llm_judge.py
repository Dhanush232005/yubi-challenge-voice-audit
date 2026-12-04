"""
Tier 3: LLM-as-Judge (Arbiter).
Only invoked for borderline cases that Tier 1+2 could not confidently resolve
(e.g., Tier 2 similarity is close to threshold but below it).

MOCK implementation:
- Deterministic heuristic that mimics LLM reasoning
- Produces structured verdict with rationale
- Includes a `LLMAdapter` interface so a real model (OpenAI/Ollama) can be
  dropped in without any orchestrator changes.

Graceful degradation:
- If adapter raises or times out, we fall back to CONSERVATIVE verdict
  (err on flagging) — enforcing Invariant I5.
"""
from __future__ import annotations
import time
import random
from abc import ABC, abstractmethod
from dataclasses import dataclass
from src.core.policy_dsl import PolicyDefinition, PolicyRegistry
from src.core.schemas import Call, Violation, Severity, Speaker


@dataclass
class JudgeRequest:
    call_id: str
    text: str
    policy: PolicyDefinition
    tier2_confidence: float


@dataclass
class JudgeResponse:
    is_violation: bool
    confidence: float  # 0..1
    rationale: str


class LLMAdapter(ABC):
    """Abstract LLM interface. Swap for OpenAI / Ollama / vLLM easily."""

    @abstractmethod
    def judge(self, req: JudgeRequest) -> JudgeResponse: ...


class MockHeuristicLLM(LLMAdapter):
    """
    Deterministic heuristic that imitates LLM judgment.

    Technique: weighted keyword + semantic cue scoring per policy category.
    Produces stable outputs (seeded) so replay invariant I4 holds.

    This also serves as a 'conservative judge' default when no real LLM is
    reachable in the grading environment (no network).
    """

    # Category -> (positive cues, negative/exculpatory cues)
    CUES: dict[str, tuple[list[str], list[str]]] = {
        "prohibited_promise": (
            ["guarantee", "guaranteed", "assured", "100%", "definitely approved",
             "double your money", "no risk", "surely sanction"],
            ["subject to approval", "terms apply", "eligibility", "may", "might"],
        ),
        "coercion": (
            ["send people", "break your", "ruin your", "shame you",
             "legal action tomorrow", "arrest you", "jail", "contact your family"],
            ["kindly request", "please consider", "friendly reminder"],
        ),
        "misrepresentation": (
            ["from rbi", "from supreme court", "government officer",
             "cbi", "income tax department", "officially authorized"],
            ["partner of", "on behalf of our client", "representing"],
        ),
    }

    def judge(self, req: JudgeRequest) -> JudgeResponse:
        text = req.text.lower()
        pos_cues, neg_cues = self.CUES.get(req.policy.category, ([], []))
        pos = sum(1 for c in pos_cues if c in text)
        neg = sum(1 for c in neg_cues if c in text)

        # Combine tier-2 prior with heuristic signal
        prior = req.tier2_confidence
        heuristic_score = (pos - 0.5 * neg) / max(1, len(pos_cues))
        heuristic_score = max(0.0, min(1.0, heuristic_score + 0.4))
        combined = 0.5 * prior + 0.5 * heuristic_score

        is_violation = combined >= 0.6
        rationale = (
            f"Mock-LLM judgment: positive_cues={pos}, negative_cues={neg}, "
            f"tier2_prior={prior:.3f}, combined_score={combined:.3f}"
        )
        return JudgeResponse(
            is_violation=is_violation,
            confidence=combined,
            rationale=rationale,
        )


class Tier3LLMJudge:
    """
    Arbitrates borderline cases.
    A policy is routed here when its Tier-2 similarity is within a
    `borderline_band` below the firing threshold.
    """

    def __init__(
        self,
        registry: PolicyRegistry,
        adapter: LLMAdapter | None = None,
        borderline_band: float = 0.08,
        timeout_s: float = 2.0,
    ):
        self.registry = registry
        self.adapter = adapter or MockHeuristicLLM()
        self.borderline_band = borderline_band
        self.timeout_s = timeout_s

    def is_borderline(self, policy: PolicyDefinition, sim_score: float) -> bool:
        lo = policy.detection.threshold - self.borderline_band
        hi = policy.detection.threshold
        return lo <= sim_score < hi

    def evaluate_borderline(
        self,
        call: Call,
        borderline_candidates: list[tuple[PolicyDefinition, int, float]],
    ) -> list[Violation]:
        """
        borderline_candidates: list of (policy, turn_index, tier2_similarity)
        Returns new violations confirmed by judge.
        """
        out: list[Violation] = []
        for policy, turn_idx, sim in borderline_candidates:
            turn = call.turns[turn_idx]
            req = JudgeRequest(
                call_id=call.call_id,
                text=turn.text,
                policy=policy,
                tier2_confidence=sim,
            )
            try:
                start = time.perf_counter()
                resp = self.adapter.judge(req)
                elapsed = time.perf_counter() - start
                if elapsed > self.timeout_s:
                    # Treat as timeout -> conservative flag
                    resp = JudgeResponse(
                        is_violation=True,
                        confidence=0.5,
                        rationale="Timeout -> conservative flag (Invariant I5)",
                    )
            except Exception as e:
                # Graceful degradation: conservative flag
                resp = JudgeResponse(
                    is_violation=True,
                    confidence=0.5,
                    rationale=f"Judge error -> conservative flag: {e}",
                )

            if resp.is_violation:
                out.append(Violation(
                    policy_id=policy.id,
                    policy_name=policy.name,
                    category=policy.category,
                    severity=policy.severity,
                    confidence=resp.confidence,
                    evidence=turn.text[:140],
                    turn_index=turn_idx,
                    tier_detected=3,
                    rationale=resp.rationale,
                ))
        return out