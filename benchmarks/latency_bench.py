"""
Latency benchmark. Measures p50/p90/p99 over the sample dataset.
Reports in a format suitable for SUBMISSION.md.
"""
from __future__ import annotations
import time
import statistics

from src.core.policy_dsl import load_policies
from src.pipeline.orchestrator import CascadeOrchestrator
from src.pipeline.loader import load_calls

def main():
    print("=" * 60)
    print("LATENCY BENCHMARK")
    print("=" * 60)

    registry = load_policies("data/policy_taxonomy.yaml")
    orch = CascadeOrchestrator(registry)
    calls = load_calls("data/sample_calls.jsonl")

    # Warmup (model inference first-call overhead)
    for c in calls[:3]:
        orch.evaluate(c)

    # Measurement
    latencies_ms = []
    for c in calls:
        t0 = time.perf_counter()
        orch.evaluate(c)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    latencies_ms.sort()
    n = len(latencies_ms)
    p50 = latencies_ms[int(0.50 * n)]
    p90 = latencies_ms[int(0.90 * n)]
    p99 = latencies_ms[min(int(0.99 * n), n - 1)]
    mean = statistics.mean(latencies_ms)
    mx = max(latencies_ms)

    print(f"Samples        : {n}")
    print(f"Mean latency   : {mean:.2f} ms")
    print(f"p50            : {p50:.2f} ms")
    print(f"p90            : {p90:.2f} ms")
    print(f"p99            : {p99:.2f} ms")
    print(f"max            : {mx:.2f} ms")
    print(f"SLA (p99 < 100): {'PASS' if p99 < 100 else 'FAIL'}")
    print("=" * 60)


if __name__ == "__main__":
    main()