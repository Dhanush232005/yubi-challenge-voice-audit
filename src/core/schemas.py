"""
Core data models. Pydantic ensures runtime validation + serialization.
All inter-tier contracts flow through these types.
"""
from __future__ import annotations
from datetime import datetime, timezone
from enum import Enum
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Speaker(str, Enum):
    AGENT = "agent"
    CUSTOMER = "customer"
    SYSTEM = "system"


class Turn(BaseModel):
    """A single utterance in a call."""
    model_config = ConfigDict(frozen=True)

    speaker: Speaker
    text: str
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)


class Call(BaseModel):
    """A voice call to be audited."""
    model_config = ConfigDict(frozen=True)

    call_id: str
    agent_id: str
    customer_id: str
    started_at: datetime
    duration_ms: int = Field(ge=0)
    turns: list[Turn]
    metadata: dict = Field(default_factory=dict)

    @property
    def full_transcript(self) -> str:
        return "\n".join(f"[{t.speaker.value}] {t.text}" for t in self.turns)

    @property
    def agent_text(self) -> str:
        return " ".join(t.text for t in self.turns if t.speaker == Speaker.AGENT)


class Violation(BaseModel):
    """A detected policy violation."""
    policy_id: str
    policy_name: str
    category: str
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: str
    turn_index: int | None = None
    tier_detected: Literal[1, 2, 3]
    rationale: str = ""


class Verdict(BaseModel):
    """Final verdict for a call."""
    call_id: str
    evaluated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    violations: list[Violation] = Field(default_factory=list)
    is_compliant: bool
    highest_severity: Severity | None = None
    tier_path: list[int] = Field(default_factory=list)  # which tiers fired
    latency_ms: float = 0.0
    policies_evaluated: int = 0

    @classmethod
    def from_violations(
        cls,
        call_id: str,
        violations: list[Violation],
        tier_path: list[int],
        latency_ms: float,
        policies_evaluated: int,
    ) -> "Verdict":
        severities = [v.severity for v in violations]
        order = [Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM, Severity.LOW]
        highest = next((s for s in order if s in severities), None)
        return cls(
            call_id=call_id,
            violations=violations,
            is_compliant=len(violations) == 0,
            highest_severity=highest,
            tier_path=tier_path,
            latency_ms=latency_ms,
            policies_evaluated=policies_evaluated,
        )