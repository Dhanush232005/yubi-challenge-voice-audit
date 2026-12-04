"""
Call loader. Reads JSONL into typed Call objects.
Streaming by default - bounded memory invariant I6.
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Iterator
from src.core.schemas import Call


def load_calls_stream(path: str | Path) -> Iterator[Call]:
    """Yield calls one by one. O(1) memory."""
    path = Path(path)
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                raw = json.loads(line)
                yield Call(**raw)
            except Exception as e:
                raise ValueError(f"Malformed call at line {line_no}: {e}") from e


def load_calls(path: str | Path) -> list[Call]:
    """Load all into memory (for small datasets / tests)."""
    return list(load_calls_stream(path))