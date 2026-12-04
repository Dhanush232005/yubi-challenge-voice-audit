"""
Command-line entrypoint. Runs end-to-end demo on sample data.
Prints a clean report + invariant check summary.
"""
from __future__ import annotations
import time
from pathlib import Path
import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich import box

from src.core.policy_dsl import load_policies
from src.core.audit_ledger import AuditLedger
from src.core.invariants import (
    check_I2_ledger_integrity,
    check_I3_latency_sla,
    check_I4_deterministic_replay,
    check_I7_policy_coverage,
)
from src.pipeline.orchestrator import CascadeOrchestrator
from src.pipeline.loader import load_calls

app = typer.Typer(no_args_is_help=True,invoke_without_command=False,)
console = Console()
@app.callback()
def main():
    """Yubi Voice Agent Audit Framework CLI."""
    pass

@app.command("run-demo")
def run_demo(
    policy_file: str = "data/policy_taxonomy.yaml",
    data_file: str = "data/sample_calls.jsonl",
    ledger_path: str | None = None,
    verify_replay: bool = True,
):
    """Execute full cascade over sample data and print invariant report."""
    console.rule("[bold cyan]Yubi Voice Agent Audit Framework")
    console.print(f"[dim]Policy file:[/] {policy_file}")
    console.print(f"[dim]Data file  :[/] {data_file}")

    t0 = time.perf_counter()
    console.print("\n[bold]Loading policies and model...[/]")
    registry = load_policies(policy_file)
    ledger = AuditLedger(storage_path=ledger_path)
    orch = CascadeOrchestrator(registry, ledger=ledger)
    console.print(
        f"  ✓ {len(registry.policies)} policies loaded "
        f"({len(registry.by_tier(1))}×T1, {len(registry.by_tier(2))}×T2)"
    )

    calls = load_calls(data_file)
    console.print(f"  ✓ {len(calls)} calls loaded\n")

    # ---- First pass ----
    console.print("[bold]Running Pass 1 (cascade evaluation)...[/]")
    verdicts = [orch.evaluate(c) for c in calls]

    # ---- Replay pass for determinism invariant ----
    verdicts2 = None
    if verify_replay:
        console.print("[bold]Running Pass 2 (replay for I4)...[/]")
        # Fresh orchestrator so no state leakage
        ledger2 = AuditLedger()
        orch2 = CascadeOrchestrator(registry, ledger=ledger2)
        verdicts2 = [orch2.evaluate(c) for c in calls]

    # ---------- Report ----------
    _print_verdicts_table(verdicts)
    _print_invariants(ledger, verdicts, verdicts2, expected_policies=len(registry.policies))

    elapsed = time.perf_counter() - t0
    console.print(f"\n[bold green]✓ Completed in {elapsed:.2f}s[/]\n")


def _print_verdicts_table(verdicts):
    tbl = Table(title="Verdict Summary", box=box.SIMPLE_HEAVY)
    tbl.add_column("Call ID", style="cyan")
    tbl.add_column("Compliant", justify="center")
    tbl.add_column("Highest Sev", style="red")
    tbl.add_column("Violations")
    tbl.add_column("Tiers")
    tbl.add_column("Latency (ms)", justify="right")
    for v in verdicts:
        ok = "✓" if v.is_compliant else "✗"
        viols = ", ".join(x.policy_id for x in v.violations) or "-"
        tbl.add_row(
            v.call_id,
            ok,
            (v.highest_severity.value if v.highest_severity else "-"),
            viols,
            "→".join(str(t) for t in v.tier_path) or "-",
            f"{v.latency_ms:.1f}",
        )
    console.print(tbl)


def _print_invariants(ledger, v1, v2, expected_policies):
    results = [
        check_I2_ledger_integrity(ledger),
        check_I3_latency_sla(v1),
        check_I7_policy_coverage(v1, expected_policies),
    ]
    if v2 is not None:
        results.append(check_I4_deterministic_replay(v1, v2))

    tbl = Table(title="Invariant Verification", box=box.SIMPLE_HEAVY)
    tbl.add_column("ID")
    tbl.add_column("Name")
    tbl.add_column("Status", justify="center")
    tbl.add_column("Detail", style="dim")
    for r in results:
        status = "[green]PASS[/]" if r.passed else "[red]FAIL[/]"
        tbl.add_row(r.invariant_id, r.name, status, r.detail)
    console.print(tbl)

    if all(r.passed for r in results):
        console.print(Panel("[bold green]ALL INVARIANTS SATISFIED[/]", border_style="green"))
    else:
        console.print(Panel("[bold red]INVARIANT FAILURE DETECTED[/]", border_style="red"))


if __name__ == "__main__":
    app()