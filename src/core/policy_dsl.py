"""
Policy DSL loader. Parses YAML taxonomy into typed PolicyDefinition objects.
This decouples policy authorship (business users) from engine code.
"""
from __future__ import annotations
from pathlib import Path
from typing import Any
import yaml
from pydantic import BaseModel, Field, ConfigDict
from src.core.schemas import Severity


class Detection(BaseModel):
    model_config = ConfigDict(extra="allow")
    type: str  # regex | semantic | wordlist | absence_check
    patterns: list[str] = Field(default_factory=list)
    anchors: list[str] = Field(default_factory=list)
    words: list[str] = Field(default_factory=list)
    threshold: float = 0.75
    context_required: list[str] = Field(default_factory=list)
    required_phrases: list[str] = Field(default_factory=list)
    scope: str | None = None
    speaker: str | None = None
    post_filters: list[dict] = Field(default_factory=list)


class PolicyDefinition(BaseModel):
    id: str
    name: str
    category: str
    severity: Severity
    tier: int = Field(ge=1, le=3)
    detection: Detection
    rationale: str = ""


class InvariantContract(BaseModel):
    id: str
    name: str
    rule: str


class PolicyRegistry(BaseModel):
    version: str
    policies: list[PolicyDefinition]
    invariants: list[InvariantContract]

    def by_tier(self, tier: int) -> list[PolicyDefinition]:
        return [p for p in self.policies if p.tier == tier]

    def by_severity(self, sev: Severity) -> list[PolicyDefinition]:
        return [p for p in self.policies if p.severity == sev]

    def get(self, policy_id: str) -> PolicyDefinition:
        for p in self.policies:
            if p.id == policy_id:
                return p
        raise KeyError(f"Policy {policy_id} not found")


def load_policies(path: str | Path) -> PolicyRegistry:
    """Load policy taxonomy from YAML. Validated via Pydantic."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Policy file not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        raw: dict[str, Any] = yaml.safe_load(f)
    return PolicyRegistry(**raw)