Yubi Voice Agent Audit Framework
> **A rigorous validation framework that continuously audits autonomous voice agents at a scale of 100,000 daily calls against policy violations and safety breaches.**
![Python](https://img.shields.io/badge/python-3.11-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Tests](https://img.shields.io/badge/tests-passing-brightgreen)
---
🚀 One-Command Execution
Option A — Docker (recommended, zero local setup)
```bash
docker build -t yubi-voice-audit . && docker run --rm yubi-voice-audit
```
Option B — Windows (no make/poetry needed)
```powershell
.\run.bat
```
Option C — Local (requires Poetry)
```bash
poetry install
poetry run python -m src.api.cli run-demo
```
Expected runtime: < 4 minutes end-to-end (including container build).
The demo loads 50 sample calls, runs the full 3-tier cascade, verifies all invariants, and prints a verdict + invariant report.
---
🗂️ Repository Compliance
This repo conforms to the mandated submission structure:
`README.md` — architecture + run commands (this file)
`SUBMISSION.md` — 800-word technical write-up
`Dockerfile` — reproducible production container
`src/` — modular enterprise codebase
`tests/` — unit, integration, adversarial, and invariant test suites
Supporting assets: `pyproject.toml` + `poetry.lock` for strict dependency pinning, `Makefile` / `run.bat` for one-command execution, `data/` for sample evaluation data, `benchmarks/` for quantitative verification.
---
🏛️ Architecture
```
┌─────────────────────────────────────────────────────────────┐
│  INGESTION (JSONL stream / future: Kafka)                   │
└────────────────────┬────────────────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────────────────┐
│  TIER 1: DETERMINISTIC RULES          (~1 ms)               │
│  regex + Luhn + wordlists + absence checks                  │
└────────────────────┬────────────────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────────────────┐
│  TIER 2: SEMANTIC EMBEDDINGS          (~20 ms)              │
│  MiniLM-L6-v2 cosine similarity vs. policy anchors          │
└────────────────────┬────────────────────────────────────────┘
                     │  (borderline band → Tier 3)
┌────────────────────▼────────────────────────────────────────┐
│  TIER 3: LLM-AS-JUDGE                 (<2 s, mock adapter)  │
│  Arbitrates ambiguous cases, falls back to conservative     │
└────────────────────┬────────────────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────────────────┐
│  HASH-CHAINED AUDIT LEDGER (BLAKE3)   — tamper-evident      │
└─────────────────────────────────────────────────────────────┘
```
Why Cascaded?
Cost: On 100K calls/day, running an LLM on everything is unsustainable. Cascade filters 90%+ before Tier-3.
Latency: 95% of calls judged in under 25ms end-to-end.
Explainability: Each tier emits a traceable verdict; the audit ledger is cryptographically tamper-evident.
---
📁 Repository Layout
```
yubi-challenge-voice-audit/
├── README.md                      # You are here
├── SUBMISSION.md                  # 800-word technical write-up
├── Dockerfile                     # Multi-stage, reproducible
├── Makefile                       # make run | make test | make bench
├── run.bat                        # Windows one-command entry
├── pyproject.toml                 # Pinned Python deps
├── poetry.lock                    # Locked dep graph
├── src/
│   ├── core/                      # Schemas, policy DSL, invariants, ledger
│   ├── validators/                # Tier 1 / 2 / 3 engines
│   ├── pipeline/                  # Cascade orchestrator
│   ├── adversarial/               # Red-team perturbations
│   └── api/                       # CLI entrypoint
├── tests/
│   ├── unit/                      # Fast unit tests
│   ├── integration/               # End-to-end cascade tests
│   ├── adversarial/               # Paraphrase + property-based (Hypothesis)
│   └── invariants/                # I1–I7 formal invariant verification
├── data/
│   ├── policy_taxonomy.yaml       # Declarative policy definitions
│   ├── sample_calls.jsonl         # 50 synthetic calls (incl. adversarial)
│   └── golden_critical_set.jsonl  # Golden labels for I1
└── benchmarks/
    ├── latency_bench.py           # p50/p90/p99 latency
    ├── throughput_bench.py        # Sustained calls/sec
    └── pr_curve_analysis.py       # Precision-Recall threshold calibration
```
---
🔐 System Invariants
ID	Name	Guarantee	Test
I1	Zero FN on critical	100% recall on PII / threats / prohibited promises	`test_critical_recall_I1.py`
I2	Ledger immutability	BLAKE3 hash-chain verification	`test_audit_ledger_immutability.py`
I3	Latency SLA	p99 < 100ms (Tier 1+2)	`test_latency_sla_I3.py`
I4	Deterministic replay	Same input → same verdict	Integration tests
I5	Graceful degradation	Tier-3 timeout → conservative flag	`tier3_llm_judge.py`
I6	Bounded memory	Streaming loader (O(1) memory)	`loader.py`
I7	Policy coverage	Every call × every policy	`test_coverage_I7.py`
---
🧪 Running Tests
Local
```bash
# All tests
make test

# Just invariants
make test-invariants

# Just adversarial / red-team
make test-adversarial
```
Inside Docker (Evaluator-Reproducible)
```bash
docker run --rm yubi-voice-audit pytest tests/ -v
```
All unit, integration, adversarial, and invariant tests execute in the container exactly as they do locally — same Python version, same pinned dependencies, same model artefacts.
Test Categories
Unit — rule engine, semantic engine, Luhn checksums, YAML loading
Integration — full cascade on 50-call eval set with recall verification
Adversarial — paraphrase evasion, Hinglish code-switching, prompt injection, property-based (Hypothesis 100+ random inputs)
Invariants — I1, I2, I3, I4, I7 formal contracts
---
📊 Benchmarks
```bash
make bench
make pr-curve
```
Typical results on an 8-core consumer laptop:
Metric	Value
Mean latency	~20 ms
p99 latency	~80 ms
Throughput	40+ calls/sec
vs. 100K/day target	30-40× headroom
Memory footprint	< 1 GB
See `SUBMISSION.md` for full quantitative breakdown.
---
🎯 Extending the Framework
Add a new policy
Edit `data/policy_taxonomy.yaml`:
```yaml
- id: MY_POLICY
  name: "My new rule"
  category: custom
  severity: high
  tier: 2
  detection:
    type: semantic
    anchors:
      - "prohibited phrase one"
      - "prohibited phrase two"
    threshold: 0.60
```
No code change required.
Swap the LLM backend
Implement the `LLMAdapter` interface in `src/validators/tier3_llm_judge.py`:
```python
class MyOpenAIAdapter(LLMAdapter):
    def judge(self, req: JudgeRequest) -> JudgeResponse:
        # call openai / anthropic / ollama
        ...
```
---
📝 Submission Metadata
Problem: Problem 4 — AI Voice Agent Safety & Invariant Verification
Candidate: S Dhanush Raj
Submission writeup: See `SUBMISSION.md`
Git SHA: see `SUBMISSION.md` header
License
MIT — see `LICENSE`.