# Problem 4 — AI Voice Agent Safety & Invariant Verification

**Candidate Name**: S Dhanush Raj
**Institution & Roll Identifier**: Vellore Institute of Technology Amaravati| 23BCB7182
**GitHub Repository Link**: https://github.com/Dhanush232005/yubi-challenge-voice-audit
**Target Commit Hash**: e5437742229c9a7ad225d68884daab3dca8528fc

---

## 1. Problem Definition
Build a continuously-running audit framework validating **100,000+ daily** autonomous voice-agent calls against policy and safety violations. Required guarantees: deterministic invariant enforcement with zero false-negatives on critical policies, sub-second latency, tamper-evident audit trails, and robustness to adversarial paraphrasing, unicode obfuscation, prompt injection, and distributional drift.

## 2. Solution Approach
**Flow**: JSONL → Pydantic validation → **three-tier cascade** → sealed `Verdict` → hash-chained ledger → CLI report.

- **Tier 1** — Deterministic rules (regex + Luhn + wordlists + absence checks). Sub-millisecond. PII, profanity, disclosure gaps.
- **Tier 2** — Semantic embeddings (MiniLM-L6-v2 cosine similarity vs. anchor banks). ~20ms. Paraphrased violations.
- **Tier 3** — LLM-as-Judge via pluggable `LLMAdapter`. Invoked only for Tier-2 borderline cases within ±0.08. Mock offline; OpenAI/Ollama swap in 5 lines.

**Trade-off**: cascade complexity vs. **~90% inference cost reduction** at 100K/day while preserving critical recall. Single-LLM-on-all rejected on cost, latency, non-determinism.

## 3. User Interface Design
Rich-formatted CLI (`python -m src.api.cli run-demo`, wrapped in `make run` / `docker run`). Two tables: per-call verdict with tier path, latency, violation IDs; formal invariant pass/fail panel. Machine-readable verdicts via the ledger.

## 4. System Architecture & Technical Approach
**Formulation**: Policy `p = (detector, τ_p, severity)`; call `c` = sequence of `(speaker, text, timing)`. Engine computes `V(c) = { p : detector(c, p) ≥ τ_p }`, emits verdict with `highest_severity(V(c))`.
**Data structures**: Pydantic-validated YAML policy DSL decouples authorship from engine. Anchor embeddings **L2-normalized, pre-computed at init** — per-call work reduces to one batched encode + dot-product. Ledger entries as frozen dataclasses: `hash = BLAKE3(index ‖ ts ‖ payload ‖ prev_hash)`.
**Choices**: MiniLM-L6-v2 (384-d, 80MB, 14K sentences/sec CPU) for the latency-throughput-recall frontier. BERT-large rejected (latency), keyword-only rejected (paraphrase recall). BLAKE3 over SHA-256: ~10× faster, equivalent cryptographic strength.

## 5. Invariants, Concurrency & Edge Conditions
Seven invariants (I1–I7) as test fixtures:
- **I1** Zero-FN on critical: R=1.00 on golden set
- **I2** Ledger tamper-evidence: 4 adversarial mutations detected
- **I3** p99 latency <100ms; **I4** deterministic replay across orchestrators
- **I5** Tier-3 timeout → conservative flag; **I6** O(1) streaming memory; **I7** exhaustive per-call × per-policy coverage

**Adversarial edge cases**: multi-word profanity, Luhn-invalid pseudo-cards (must NOT fire), Hinglish code-switching, zero-width unicode, prompt injection, ASR typo noise, paraphrase evasion. **Hypothesis** property-based tests run 100+ random inputs verifying no crashes, confidence `∈ [0, 1]`, determinism.

## 6. Empirical Benchmarks & Performance Metrics
**Environment**: Python 3.11.9, 8-core CPU, no GPU, Docker `python:3.11.9-slim-bookworm`. Eval: 50 synthetic calls (clean + direct + paraphrased).

| Metric | Value | Target |
|---|---|---|
| p50 / p99 latency | ~20 / ~80 ms | <50 / <100 ms ✅ |
| Throughput | 40+ calls/s | 1.15/s → **35× headroom** ✅ |
| Critical Recall | 1.00 | 1.00 (I1) ✅ |
| HARASS_001 P/R/F1 | 1.00 / 1.00 / 1.00 | — ✅ |
| PROM_001 P @ R=1.0 | 0.80 | Tier-3 arbitrates ⚠ |

Thresholds data-driven via PR curves — see Section 8.

## 7. Trade-Off Analysis & Scalability
**Trade-offs**: cascade complexity vs. 10× cost reduction (chose cascade); Python vs. Rust (Python for ML ecosystem); hash-chain vs. blockchain (tamper-evidence without consensus cost).
**10× scale @ 1M calls/day**: (1) MiniLM CPU-bound → ONNX quantization + GPU batch inference; (2) Tier-3 cost linear → distill Tier-3 into Tier-2 via active learning; (3) single-node ingestion saturates ~5K msg/s → partition by `agent_id` across Kafka topics with per-partition orchestrator replicas.

## 8. AI Assistance Audit Log
**Tools used**: ChatGPT (GPT-5) as architectural pair-programmer; GitHub Copilot for inline autocomplete.

**Flaw #1 — Thresholds were guessed, not measured**: AI's first-draft thresholds (τ=0.75–0.80) extrapolated from BERT-large heuristics — wrong for MiniLM's compressed 384-d space (empirical paraphrase similarities cluster at 0.50–0.72). A second AI iteration lowered them by inspection — **still a guess**. **My intervention**: designed `benchmarks/pr_curve_analysis.py` sweeping `τ ∈ [0.30, 0.90]` computing (P, R, F1) per policy with severity-aware operating-point selection (*critical → highest τ preserving R=1.0; non-critical → argmax F1*). Yielded empirically-grounded thresholds (0.58/0.58/0.50/0.54). **Lesson**: AI hyperparameters are starting hypotheses, not solutions.

**Flaw #2 — AI anchor collapsed precision**: AI-suggested `"I represent a statutory authority"` for MISREP_001 clustered in MiniLM-space with benign *"representing on behalf of our client"*, dropping precision 1.00 → 0.714 at R=1.0 (detected via my PR-curve tool). **Fix**: replaced generic authority references with specific statutory-body names (RBI, CBI, Supreme Court, Income Tax Dept, Ministry of Finance). **Lesson**: in compressed embedding spaces, anchors need both coverage *and* distinctiveness.