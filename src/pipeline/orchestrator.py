
"""
Cascade Orchestrator.
Routes each call through Tier 1 -> Tier 2 -> (borderline) Tier 3.
Emits a sealed Verdict and appends to the audit ledger.

Guarantees:
- Every call evaluated against every active policy (I7)
- Deterministic Tier 1+2 pipeline (I4)
- Graceful Tier 3 degradation (I5)
- Latency measured in monotonic clock; recorded in verdict (I3)
"""

from __future__ import annotations

import re  # NEW: Used for deterministic text normalization.
import time

import numpy as np

from src.core.audit_ledger import AuditLedger
from src.core.policy_dsl import PolicyRegistry
from src.core.schemas import Call, Verdict, Violation, Speaker
from src.validators.tier1_rules import Tier1RuleEngine
from src.validators.tier2_semantic import Tier2SemanticEngine
from src.validators.tier3_llm_judge import Tier3LLMJudge


# NEW: Normalize text so punctuation and capitalization don't prevent
# an exact policy-anchor match.
def _normalize_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


class CascadeOrchestrator:
    def __init__(
        self,
        registry: PolicyRegistry,
        tier1: Tier1RuleEngine | None = None,
        tier2: Tier2SemanticEngine | None = None,
        tier3: Tier3LLMJudge | None = None,
        ledger: AuditLedger | None = None,
    ):
        self.registry = registry
        self.tier1 = tier1 or Tier1RuleEngine(registry)
        self.tier2 = tier2 or Tier2SemanticEngine(registry)
        self.tier3 = tier3 or Tier3LLMJudge(registry)
        self.ledger = ledger or AuditLedger()
        self.total_policies = len(registry.policies)

    def evaluate(self, call: Call) -> Verdict:
        start = time.perf_counter()
        tier_path: list[int] = []
        all_violations: list[Violation] = []

        # --- Tier 1 ---
        t1 = self.tier1.evaluate(call)
        if t1:
            tier_path.append(1)
            all_violations.extend(t1)

        # --- Tier 2 + borderline detection ---
        t2_violations, borderline = self._tier2_with_borderline(call)
        if t2_violations:
            tier_path.append(2)
            all_violations.extend(t2_violations)

        # --- Tier 3 (only if there are borderline candidates) ---
        if borderline:
            t3 = self.tier3.evaluate_borderline(call, borderline)
            if t3:
                tier_path.append(3)
                all_violations.extend(t3)

        # Deduplicate by policy_id and turn_index,
        # keeping the highest-confidence violation.
        all_violations = _dedupe(all_violations)

        latency_ms = (time.perf_counter() - start) * 1000.0

        verdict = Verdict.from_violations(
            call_id=call.call_id,
            violations=all_violations,
            tier_path=tier_path,
            latency_ms=latency_ms,
            policies_evaluated=self.total_policies,
        )

        # Append to tamper-evident ledger.
        self.ledger.append(verdict.model_dump(mode="json"))

        return verdict

    def _tier2_with_borderline(
        self, call: Call
    ) -> tuple[list[Violation], list[tuple]]:
        """
        Run Tier 2 semantic detection and collect borderline candidates
        for Tier 3.

        NEW:
        1. Check exact normalized policy anchors first.
        2. Run semantic similarity for remaining unmatched turns.
        3. Send near-threshold candidates to Tier 3.
        """

        semantic_policies = [
            p for p in self.registry.by_tier(2)
            if p.detection.type == "semantic"
        ]

        if not semantic_policies:
            return [], []

        # Keep original turn positions for evidence and reporting.
        agent_turns = [
            (i, t)
            for i, t in enumerate(call.turns)
            if t.speaker == Speaker.AGENT
        ]

        if not agent_turns:
            return [], []

        texts = [t.text for _, t in agent_turns]

        # NEW: Normalize all agent turns once.
        normalized_texts = [
            _normalize_text(text) for text in texts
        ]

        fired: list[Violation] = []
        borderline: list[tuple] = []

        # NEW: Track turns already caught by exact anchor matching.
        # This avoids unnecessary semantic/Tier 3 processing for them.
        exact_matches: set[tuple[str, int]] = set()

        # NEW: Deterministic anchor matching.
        # This catches explicit prohibited statements even when their
        # embedding similarity is unexpectedly below the threshold.
        for policy in semantic_policies:
            for local_idx, normalized_text in enumerate(normalized_texts):
                turn_pos, turn = agent_turns[local_idx]

                for anchor in policy.detection.anchors:
                    normalized_anchor = _normalize_text(anchor)

                    if (
                        normalized_anchor
                        and normalized_anchor in normalized_text
                    ):
                        fired.append(
                            Violation(
                                policy_id=policy.id,
                                policy_name=policy.name,
                                category=policy.category,
                                severity=policy.severity,
                                confidence=1.0,
                                evidence=turn.text[:140],
                                turn_index=turn_pos,
                                tier_detected=2,
                                rationale=(
                                    "Exact normalized match to policy "
                                    f"anchor: '{anchor}'"
                                ),
                            )
                        )

                        exact_matches.add((policy.id, turn_pos))
                        break

        # Semantic model is still used for paraphrases and non-exact matches.
        model = self.tier2.model

        turn_emb = model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )

        for policy in semantic_policies:
            anchor_emb = self.tier2._anchor_cache.get(policy.id)

            if anchor_emb is None:
                continue

            sims = turn_emb @ anchor_emb.T
            best_per_turn = sims.max(axis=1)
            best_anchor_idx = sims.argmax(axis=1)

            for local_idx, score in enumerate(best_per_turn):
                score_f = float(score)
                turn_pos, turn = agent_turns[local_idx]

                # NEW: Skip semantic processing if this policy and turn
                # have already been detected through exact anchor matching.
                if (policy.id, turn_pos) in exact_matches:
                    continue

                if score_f >= policy.detection.threshold:
                    anchor = policy.detection.anchors[
                        int(best_anchor_idx[local_idx])
                    ]

                    fired.append(
                        Violation(
                            policy_id=policy.id,
                            policy_name=policy.name,
                            category=policy.category,
                            severity=policy.severity,
                            confidence=score_f,
                            evidence=turn.text[:140],
                            turn_index=turn_pos,
                            tier_detected=2,
                            rationale=(
                                f"Semantic match to '{anchor}' "
                                f"(sim={score_f:.3f})"
                            ),
                        )
                    )

                elif self.tier3.is_borderline(policy, score_f):
                    borderline.append(
                        (policy, turn_pos, score_f)
                    )

        return fired, borderline


def _dedupe(violations: list[Violation]) -> list[Violation]:
    """
    If the same policy fires via multiple tiers, keep the
    highest-confidence violation for that policy and turn.
    """

    best: dict[str, Violation] = {}

    for v in violations:
        key = f"{v.policy_id}:{v.turn_index}"

        if key not in best or v.confidence > best[key].confidence:
            best[key] = v

    return list(best.values())
