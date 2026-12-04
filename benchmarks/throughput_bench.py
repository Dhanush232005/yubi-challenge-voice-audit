"""
Throughput benchmark. Measures sustained calls/sec.
Simulates the 100K/day workload (~1.15 calls/sec sustained, 10x peak = ~12/s).
"""
from __future__ import annotations
import time
from src.core.policy_dsl import load_policies
from src.pipeline.orchestrator import CascadeOrchestrator
from src.pipeline.loader import load_calls


def main():
    print("=" * 60)
    print("THROUGHPUT BENCHMARK")
    print("=" * 60)

    registry = load_policies("data/policy_taxonomy.yaml")
    orch = CascadeOrchestrator(registry)
    calls = load_calls("data/sample_calls.jsonl")

    # Warmup
    for c in calls[:3]:
        orch.evaluate(c)

    # Run N iterations over dataset
    N_REPEATS = 5
    workload = calls * N_REPEATS
    total = len(workload)

    t0 = time.perf_counter()
    for c in workload:
        orch.evaluate(c)
    elapsed = time.perf_counter() - t0

    throughput = total / elapsed
    sustained_target = 100_000 / 86_400  # calls/sec for 100K/day
    peak_10x = sustained_target * 10

    print(f"Calls processed : {total}")
    print(f"Elapsed         : {elapsed:.2f} s")
    print(f"Throughput      : {throughput:.2f} calls/sec")
    print(f"Target sustained: {sustained_target:.2f} calls/sec (100K/day)")
    print(f"Target 10x peak : {peak_10x:.2f} calls/sec")
    print(f"Headroom vs sust: {throughput / sustained_target:.1f}x")
    print(f"Headroom vs peak: {throughput / peak_10x:.1f}x")
    print("=" * 60)


if __name__ == "__main__":
    main()