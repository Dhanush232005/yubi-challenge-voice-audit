Yubi Voice Agent Audit Framework
> \*\*A rigorous validation framework that continuously audits autonomous voice agents at a scale of 100,000 daily calls against policy violations and safety breaches.\*\*
![Python](https://img.shields.io/badge/python-3.11-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Tests](https://img.shields.io/badge/tests-passing-brightgreen)
---
One-Command Execution
Option A — Docker (recommended, zero local setup)
```bash
docker build -t yubi-voice-audit .
docker run --rm yubi-voice-audit

### Running Tests Inside Docker (Evaluator-Reproducible)

```bash
docker run --rm yubi-voice-audit pytest tests/ -v