"""
Tier 2: Semantic Classifier.
Uses sentence-transformers embeddings + cosine similarity vs. policy anchors.
Catches paraphrased violations that Tier 1 regex cannot.

Design choices:
- MiniLM-L6-v2: 80MB, 14k sents/sec on CPU, strong semantic signal
- Pre-compute anchor embeddings at init (amortized cost)
- Deterministic: same input text always yields same embedding
- Batch inference: amortize overhead across turns
"""
from __future__ import annotations
import numpy as np
from functools import lru_cache
from sentence_transformers import SentenceTransformer
from src.core.policy_dsl import PolicyDefinition, PolicyRegistry
from src.core.schemas import Call, Violation, Speaker


DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


class Tier2SemanticEngine:
    """
    Embedding-based semantic matcher.
    For each tier-2 policy with 'semantic' detection, we embed its anchors once
    and compare each agent turn against all anchors via cosine similarity.
    """

    def __init__(self, registry: PolicyRegistry, model_name: str = DEFAULT_MODEL):
        self.registry = registry
        self.model = SentenceTransformer(model_name)
        self.policies = [
            p for p in registry.by_tier(2) if p.detection.type == "semantic"
        ]
        self._anchor_cache: dict[str, np.ndarray] = {}
        self._precompute_anchors()

    def _precompute_anchors(self) -> None:
        """Embed all anchor phrases up-front. Critical for latency."""
        for policy in self.policies:
            if not policy.detection.anchors:
                continue
            embeddings = self.model.encode(
                policy.detection.anchors,
                convert_to_numpy=True,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            self._anchor_cache[policy.id] = embeddings

    def evaluate(self, call: Call) -> list[Violation]:
        agent_turns = [(i, t) for i, t in enumerate(call.turns) if t.speaker == Speaker.AGENT]
        if not agent_turns:
            return []
        texts = [t.text for _, t in agent_turns]
        # Batch encode all agent utterances in one call
        turn_embeddings = self.model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        violations: list[Violation] = []
        for policy in self.policies:
            anchor_emb = self._anchor_cache.get(policy.id)
            if anchor_emb is None:
                continue
            # cosine sim == dot product (vectors are L2-normalized)
            sims = turn_embeddings @ anchor_emb.T  # shape (n_turns, n_anchors)
            best_per_turn = sims.max(axis=1)
            best_anchor_idx = sims.argmax(axis=1)
            for local_idx, score in enumerate(best_per_turn):
                if float(score) >= policy.detection.threshold:
                    turn_pos, turn = agent_turns[local_idx]
                    anchor_hit = policy.detection.anchors[int(best_anchor_idx[local_idx])]
                    violations.append(Violation(
                        policy_id=policy.id,
                        policy_name=policy.name,
                        category=policy.category,
                        severity=policy.severity,
                        confidence=float(score),
                        evidence=_truncate(turn.text),
                        turn_index=turn_pos,
                        tier_detected=2,
                        rationale=f"Semantic match to anchor: '{anchor_hit}' (sim={score:.3f})",
                    ))
        return violations


def _truncate(s: str, limit: int = 140) -> str:
    return s if len(s) <= limit else s[: limit - 3] + "..."