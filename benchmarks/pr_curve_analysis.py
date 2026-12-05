"""
Precision-Recall curve analysis for threshold calibration.

For each semantic policy:
  1. Compute max cosine similarity on every call in the eval set
  2. Use metadata.expected_violations as ground truth
  3. Sweep thresholds in [0.30, 0.90]
  4. Compute Precision, Recall, F1 at each threshold
  5. Recommend operating point:
       - CRITICAL -> smallest threshold achieving Recall=1.0
       - Else     -> threshold maximizing F1

Outputs:
  - Console tables (rich)
  - benchmarks/pr_report.json  (machine-readable)
  - benchmarks/recommended_thresholds.yaml  (drop-in override)
"""
from __future__ import annotations
import json
from pathlib import Path
from dataclasses import dataclass, asdict
import numpy as np
from rich.console import Console
from rich.table import Table
from rich import box

from src.core.policy_dsl import load_policies, PolicyRegistry, PolicyDefinition
from src.core.schemas import Call, Speaker, Severity
from src.pipeline.loader import load_calls
from src.validators.tier2_semantic import Tier2SemanticEngine


console = Console()

THRESHOLD_GRID = np.round(np.arange(0.30, 0.91, 0.02), 2)


@dataclass
class PolicyMetrics:
    policy_id: str
    severity: str
    threshold: float
    precision: float
    recall: float
    f1: float
    tp: int
    fp: int
    fn: int
    tn: int


@dataclass
class PolicyRecommendation:
    policy_id: str
    severity: str
    current_threshold: float
    recommended_threshold: float
    strategy: str
    recall_at_rec: float
    precision_at_rec: float
    f1_at_rec: float
    pr_curve: list[dict]


def _max_similarity_per_call(
    engine: Tier2SemanticEngine,
    policy: PolicyDefinition,
    calls: list[Call],
) -> np.ndarray:
    """
    For each call, compute max cosine-sim across (agent turns × policy anchors).
    Returns array of shape (n_calls,).
    """
    anchor_emb = engine._anchor_cache[policy.id]
    scores = np.zeros(len(calls), dtype=np.float32)
    for i, call in enumerate(calls):
        agent_texts = [t.text for t in call.turns if t.speaker == Speaker.AGENT]
        if not agent_texts:
            scores[i] = 0.0
            continue
        turn_emb = engine.model.encode(
            agent_texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        sims = turn_emb @ anchor_emb.T   # (n_turns, n_anchors)
        scores[i] = float(sims.max())
    return scores


def _confusion(scores: np.ndarray, labels: np.ndarray, thresh: float) -> tuple[int, int, int, int]:
    pred = scores >= thresh
    tp = int(((pred == 1) & (labels == 1)).sum())
    fp = int(((pred == 1) & (labels == 0)).sum())
    fn = int(((pred == 0) & (labels == 1)).sum())
    tn = int(((pred == 0) & (labels == 0)).sum())
    return tp, fp, fn, tn


def _prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    return prec, rec, f1


def analyze_policy(
    policy: PolicyDefinition,
    scores: np.ndarray,
    labels: np.ndarray,
) -> PolicyRecommendation:
    rows: list[PolicyMetrics] = []
    for t in THRESHOLD_GRID:
        tp, fp, fn, tn = _confusion(scores, labels, float(t))
        p, r, f = _prf(tp, fp, fn)
        rows.append(PolicyMetrics(
            policy_id=policy.id,
            severity=policy.severity.value,
            threshold=float(t),
            precision=round(p, 4),
            recall=round(r, 4),
            f1=round(f, 4),
            tp=tp, fp=fp, fn=fn, tn=tn,
        ))

    # Strategy: CRITICAL => smallest threshold with Recall==1.0, else argmax F1
    if policy.severity == Severity.CRITICAL:
        perfect_recall = [r for r in rows if r.recall >= 0.9999]
        if perfect_recall:
            # Among all with recall==1.0, pick HIGHEST threshold (best precision)
            chosen = max(perfect_recall, key=lambda x: x.threshold)
            strategy = "CRITICAL: highest threshold preserving Recall=1.0"
        else:
            # No threshold gives perfect recall - take max recall
            chosen = max(rows, key=lambda x: (x.recall, x.precision))
            strategy = "CRITICAL: max recall (WARN: perfect recall unreachable)"
    else:
        chosen = max(rows, key=lambda x: (x.f1, x.recall))
        strategy = "NON-CRITICAL: max F1"

    return PolicyRecommendation(
        policy_id=policy.id,
        severity=policy.severity.value,
        current_threshold=policy.detection.threshold,
        recommended_threshold=chosen.threshold,
        strategy=strategy,
        recall_at_rec=chosen.recall,
        precision_at_rec=chosen.precision,
        f1_at_rec=chosen.f1,
        pr_curve=[asdict(r) for r in rows],
    )


def main():
    console.rule("[bold cyan]Precision-Recall Curve Analysis")
    console.print("Model: sentence-transformers/all-MiniLM-L6-v2")

    registry: PolicyRegistry = load_policies("data/policy_taxonomy.yaml")
    calls = load_calls("data/sample_calls.jsonl")
    console.print(f"Loaded {len(calls)} eval calls")

    engine = Tier2SemanticEngine(registry)
    semantic_policies = [
        p for p in registry.by_tier(2) if p.detection.type == "semantic"
    ]
    console.print(f"Analyzing {len(semantic_policies)} semantic policies\n")

    recommendations: list[PolicyRecommendation] = []

    for policy in semantic_policies:
        console.rule(f"[yellow]{policy.id} - {policy.name}")
        # Ground truth
        labels = np.array([
            1 if policy.id in call.metadata.get("expected_violations", []) else 0
            for call in calls
        ], dtype=np.int32)
        pos, neg = int(labels.sum()), int((labels == 0).sum())
        console.print(f"Ground truth: {pos} positives, {neg} negatives")

        if pos == 0:
            console.print(f"[red]SKIP[/] - no positive examples in eval set")
            continue

        # Score all calls
        scores = _max_similarity_per_call(engine, policy, calls)
        console.print(
            f"Score dist: min={scores.min():.3f}  "
            f"median={float(np.median(scores)):.3f}  "
            f"max={scores.max():.3f}"
        )
        pos_scores = scores[labels == 1]
        neg_scores = scores[labels == 0]
        if len(pos_scores):
            console.print(
                f"[green]Positive-class scores:[/]  "
                f"min={pos_scores.min():.3f}  "
                f"mean={pos_scores.mean():.3f}  "
                f"max={pos_scores.max():.3f}"
            )
        if len(neg_scores):
            console.print(
                f"[red]Negative-class scores:[/]  "
                f"min={neg_scores.min():.3f}  "
                f"mean={neg_scores.mean():.3f}  "
                f"max={neg_scores.max():.3f}"
            )

        rec = analyze_policy(policy, scores, labels)
        recommendations.append(rec)

        # Pretty PR table (abridged - every 4th threshold + key points)
        tbl = Table(box=box.SIMPLE, title=f"PR Curve: {policy.id}")
        tbl.add_column("Threshold", justify="right")
        tbl.add_column("Precision", justify="right")
        tbl.add_column("Recall", justify="right")
        tbl.add_column("F1", justify="right")
        tbl.add_column("TP/FP/FN", justify="right")
        tbl.add_column("Pick", justify="center")

        for row in rec.pr_curve:
            is_pick = abs(row["threshold"] - rec.recommended_threshold) < 1e-6
            if not (is_pick or int(row["threshold"] * 100) % 4 == 0):
                continue
            marker = "[bold green]<--[/]" if is_pick else ""
            tbl.add_row(
                f"{row['threshold']:.2f}",
                f"{row['precision']:.3f}",
                f"{row['recall']:.3f}",
                f"{row['f1']:.3f}",
                f"{row['tp']}/{row['fp']}/{row['fn']}",
                marker,
            )
        console.print(tbl)
        console.print(
            f"[bold]Recommendation[/]: threshold = [cyan]{rec.recommended_threshold:.2f}[/] "
            f"(currently {rec.current_threshold:.2f})"
        )
        console.print(f"Strategy: {rec.strategy}")
        console.print(
            f"At recommended: P={rec.precision_at_rec:.3f}  "
            f"R={rec.recall_at_rec:.3f}  F1={rec.f1_at_rec:.3f}\n"
        )

    # ---- Summary table ----
    console.rule("[bold cyan]Final Recommendations")
    summary = Table(box=box.HEAVY_HEAD)
    summary.add_column("Policy")
    summary.add_column("Severity")
    summary.add_column("Current")
    summary.add_column("Recommended", style="bold green")
    summary.add_column("Δ", justify="right")
    summary.add_column("Precision")
    summary.add_column("Recall")
    summary.add_column("F1")
    for r in recommendations:
        delta = r.recommended_threshold - r.current_threshold
        delta_s = f"{delta:+.2f}"
        summary.add_row(
            r.policy_id,
            r.severity,
            f"{r.current_threshold:.2f}",
            f"{r.recommended_threshold:.2f}",
            delta_s,
            f"{r.precision_at_rec:.3f}",
            f"{r.recall_at_rec:.3f}",
            f"{r.f1_at_rec:.3f}",
        )
    console.print(summary)

    # ---- Write artefacts ----
    out_dir = Path("benchmarks")
    out_dir.mkdir(exist_ok=True)

    report_path = out_dir / "pr_report.json"
    with report_path.open("w", encoding="utf-8") as f:
        json.dump([asdict(r) for r in recommendations], f, indent=2)
    console.print(f"\n[green]Saved[/] detailed PR report: {report_path}")

    yaml_path = out_dir / "recommended_thresholds.yaml"
    with yaml_path.open("w", encoding="utf-8") as f:
        f.write("# Auto-generated by benchmarks/pr_curve_analysis.py\n")
        f.write("# Apply these thresholds to data/policy_taxonomy.yaml\n\n")
        for r in recommendations:
            f.write(f"{r.policy_id}: {r.recommended_threshold:.2f}  "
                    f"# was {r.current_threshold:.2f} | "
                    f"P={r.precision_at_rec:.3f} R={r.recall_at_rec:.3f} "
                    f"F1={r.f1_at_rec:.3f}\n")
    console.print(f"[green]Saved[/] threshold overrides: {yaml_path}")

    # ---- Exit code hint ----
    unsafe = [r for r in recommendations
              if r.severity == "critical" and r.recall_at_rec < 1.0]
    if unsafe:
        console.print(
            f"\n[bold red]WARNING[/]: {len(unsafe)} critical policies cannot reach "
            f"Recall=1.0 on this eval set. Expand anchors or dataset:"
        )
        for r in unsafe:
            console.print(f"  - {r.policy_id}: max recall = {r.recall_at_rec:.3f}")
    else:
        console.print("\n[bold green]All critical policies achieve Recall=1.0[/]")


if __name__ == "__main__":
    main()