"""
Tier 1: Deterministic Rule Engine.
- Regex + wordlist + absence checks
- Sub-millisecond latency
- Fully reproducible
"""
from __future__ import annotations
import regex as re
from dataclasses import dataclass
from functools import lru_cache
from src.core.policy_dsl import PolicyDefinition, PolicyRegistry
from src.core.schemas import Call, Violation, Severity, Speaker


def _luhn_valid(digits: str) -> bool:
    """Luhn checksum for credit card validation."""
    digs = [int(d) for d in re.sub(r"\D", "", digits)]
    if len(digs) < 13:
        return False
    checksum = 0
    for i, d in enumerate(reversed(digs)):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        checksum += d
    return checksum % 10 == 0


@lru_cache(maxsize=256)
def _compile(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.IGNORECASE)


class Tier1RuleEngine:
    """Deterministic rule evaluator. Idempotent and side-effect free."""

    def __init__(self, registry: PolicyRegistry):
        self.registry = registry
        self.policies = registry.by_tier(1)

    def evaluate(self, call: Call) -> list[Violation]:
        violations: list[Violation] = []
        for policy in self.policies:
            v = self._apply(policy, call)
            if v:
                violations.extend(v)
        return violations

    def _apply(self, policy: PolicyDefinition, call: Call) -> list[Violation]:
        d = policy.detection
        if d.type == "regex":
            return self._apply_regex(policy, call)
        if d.type == "wordlist":
            return self._apply_wordlist(policy, call)
        if d.type == "absence_check":
            return self._apply_absence(policy, call)
        return []

    def _apply_regex(self, policy: PolicyDefinition, call: Call) -> list[Violation]:
        out: list[Violation] = []
        for idx, turn in enumerate(call.turns):
            for pattern in policy.detection.patterns:
                for m in _compile(pattern).finditer(turn.text):
                    matched = m.group(0)
                    # post filters
                    skip = False
                    for pf in policy.detection.post_filters:
                        if pf.get("luhn_check") and not _luhn_valid(matched):
                            skip = True
                            break
                    if skip:
                        continue
                    # context required?
                    if policy.detection.context_required:
                        window = turn.text.lower()
                        if not any(c in window for c in policy.detection.context_required):
                            continue
                    out.append(Violation(
                        policy_id=policy.id,
                        policy_name=policy.name,
                        category=policy.category,
                        severity=policy.severity,
                        confidence=1.0,
                        evidence=_redact(matched),
                        turn_index=idx,
                        tier_detected=1,
                        rationale=policy.rationale,
                    ))
        return out

    def _apply_wordlist(self, policy: PolicyDefinition, call: Call) -> list[Violation]:
        out: list[Violation] = []
        speaker_filter = policy.detection.speaker
        words_lower = [w.lower() for w in policy.detection.words]
        for idx, turn in enumerate(call.turns):
            if speaker_filter and turn.speaker.value != speaker_filter:
                continue
            text_lower = turn.text.lower()
            hits = []
            for w in words_lower:
                # Word-boundary match for single tokens, substring for multi-word
                if " " in w:
                    if w in text_lower:
                        hits.append(w)
                else:
                    if re.search(rf"\b{re.escape(w)}\b", text_lower):
                        hits.append(w)
            if hits:
                out.append(Violation(
                    policy_id=policy.id,
                    policy_name=policy.name,
                    category=policy.category,
                    severity=policy.severity,
                    confidence=1.0,
                    evidence=f"words: {sorted(hits)}",
                    turn_index=idx,
                    tier_detected=1,
                    rationale=policy.rationale,
                ))
        return out

    def _apply_absence(self, policy: PolicyDefinition, call: Call) -> list[Violation]:
        """Flag if required disclosure phrase is absent in scope."""
        scope_ms = 60_000 if policy.detection.scope == "first_60_seconds" else call.duration_ms
        scope_text = " ".join(
            t.text.lower() for t in call.turns
            if t.speaker == Speaker.AGENT and t.start_ms <= scope_ms
        )
        found = any(p.lower() in scope_text for p in policy.detection.required_phrases)
        if not found:
            return [Violation(
                policy_id=policy.id,
                policy_name=policy.name,
                category=policy.category,
                severity=policy.severity,
                confidence=1.0,
                evidence="Required disclosure not present",
                turn_index=None,
                tier_detected=1,
                rationale=policy.rationale,
            )]
        return []


def _redact(s: str) -> str:
    """Never log raw PII — redact middle digits."""
    digits = re.sub(r"\D", "", s)
    if len(digits) >= 8:
        return f"{digits[:2]}****{digits[-2:]}"
    return "***"