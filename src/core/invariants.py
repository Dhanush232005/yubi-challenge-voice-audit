"""
Formal invariant contracts. Each returns (passed: bool, detail: str).
These are enforced in tests AND can be run as live health checks.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Callable
from src.core.audit_ledger import AuditLedger
from src.core.schemas import Verdict, Severity


@dataclass
class InvariantResult:
    invariant_id: str
    name: str
    passed: bool
    detail: str


# ---------- Invariant implementations ----------

def check_I1_critical_recall(
    verdicts: list[Verdict],
    golden_critical_ids: set[str],
) -> InvariantResult:
    """I1: Every call known to contain a critical violation must be flagged."""
    missed = []
    for v in verdicts:
        if v.call_id in golden_critical_ids:
            if v.is_compliant or v.highest_severity != Severity.CRITICAL:
                missed.append(v.call_id)
    passed = len(missed) == 0
    return InvariantResult(
        "I1",
        "Zero false negative on critical policies",
        passed,
        f"Missed critical: {missed}" if missed else "All critical violations detected",
    )


def check_I2_ledger_integrity(ledger: AuditLedger) -> InvariantResult:
    ok, detail = ledger.verify()
    return InvariantResult("I2", "Audit ledger immutability", ok, detail)


def check_I3_latency_sla(verdicts: list[Verdict], p99_ms_bound: float = 100.0) -> InvariantResult:
    if not verdicts:
        return InvariantResult("I3", "Latency SLA", True, "No verdicts to measure")
    latencies = sorted(v.latency_ms for v in verdicts)
    idx = max(0, int(0.99 * len(latencies)) - 1)
    p99 = latencies[idx]
    passed = p99 < p99_ms_bound
    return InvariantResult(
        "I3", "Latency SLA (p99 < 100ms)", passed, f"Measured p99={p99:.2f}ms"
    )


def check_I4_deterministic_replay(
    run1: list[Verdict], run2: list[Verdict]
) -> InvariantResult:
    """Tier 1+2 verdicts must be identical across runs."""
    if len(run1) != len(run2):
        return InvariantResult("I4", "Deterministic replay", False, "Verdict count differs")
    mismatches = []
    for a, b in zip(run1, run2):
        a_sig = sorted((v.policy_id for v in a.violations if v.tier_detected <= 2))
        b_sig = sorted((v.policy_id for v in b.violations if v.tier_detected <= 2))
        if a_sig != b_sig:
            mismatches.append(a.call_id)
    passed = len(mismatches) == 0
    return InvariantResult(
        "I4",
        "Deterministic replay",
        passed,
        f"Mismatches: {mismatches}" if mismatches else "All runs deterministic",
    )


def check_I7_policy_coverage(verdicts: list[Verdict], expected_policy_count: int) -> InvariantResult:
    violations_by_call = [v.policies_evaluated for v in verdicts]
    all_covered = all(c == expected_policy_count for c in violations_by_call)
    return InvariantResult(
        "I7",
        "Policy coverage",
        all_covered,
        f"Expected {expected_policy_count} evaluations per call",
    )


InvariantCheck = Callable[..., InvariantResult]