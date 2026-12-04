"""
Append-only, hash-chained audit ledger.
Guarantees tamper evidence via BLAKE3 hash chain:
    entry[n].hash = BLAKE3(entry[n].payload || entry[n-1].hash)

Any mutation of any historical entry invalidates all subsequent hashes.
"""
from __future__ import annotations
import json
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
import blake3

GENESIS_HASH = "0" * 64


@dataclass(frozen=True)
class LedgerEntry:
    index: int
    timestamp: str
    payload: dict
    prev_hash: str
    entry_hash: str

    @staticmethod
    def compute_hash(index: int, timestamp: str, payload: dict, prev_hash: str) -> str:
        serialized = json.dumps(
            {"index": index, "timestamp": timestamp, "payload": payload, "prev_hash": prev_hash},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return blake3.blake3(serialized).hexdigest()


class AuditLedger:
    """Thread-safe append-only ledger with hash chain verification."""

    def __init__(self, storage_path: str | Path | None = None):
        self._entries: list[LedgerEntry] = []
        self._lock = threading.Lock()
        self._storage_path = Path(storage_path) if storage_path else None
        if self._storage_path and self._storage_path.exists():
            self._load_from_disk()

    def append(self, payload: dict) -> LedgerEntry:
        """Append new verdict to the ledger. Returns the sealed entry."""
        with self._lock:
            index = len(self._entries)
            prev_hash = self._entries[-1].entry_hash if self._entries else GENESIS_HASH
            timestamp = datetime.now(timezone.utc).isoformat()
            entry_hash = LedgerEntry.compute_hash(index, timestamp, payload, prev_hash)
            entry = LedgerEntry(
                index=index,
                timestamp=timestamp,
                payload=payload,
                prev_hash=prev_hash,
                entry_hash=entry_hash,
            )
            self._entries.append(entry)
            if self._storage_path:
                self._persist_entry(entry)
            return entry

    def verify(self) -> tuple[bool, str]:
        """
        Verify the integrity of the full chain.
        Returns (is_valid, detail_message).
        O(n) in number of entries.
        """
        prev_hash = GENESIS_HASH
        for i, entry in enumerate(self._entries):
            if entry.index != i:
                return False, f"Index mismatch at position {i}: got {entry.index}"
            if entry.prev_hash != prev_hash:
                return False, f"Broken chain at index {i}: prev_hash mismatch"
            recomputed = LedgerEntry.compute_hash(
                entry.index, entry.timestamp, entry.payload, entry.prev_hash
            )
            if recomputed != entry.entry_hash:
                return False, f"Tampered entry at index {i}: hash mismatch"
            prev_hash = entry.entry_hash
        return True, f"Chain valid: {len(self._entries)} entries"

    def __len__(self) -> int:
        return len(self._entries)

    def __iter__(self) -> Iterator[LedgerEntry]:
        return iter(self._entries)

    def get(self, index: int) -> LedgerEntry:
        return self._entries[index]

    def _persist_entry(self, entry: LedgerEntry) -> None:
        assert self._storage_path is not None
        self._storage_path.parent.mkdir(parents=True, exist_ok=True)
        with self._storage_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry.__dict__) + "\n")

    def _load_from_disk(self) -> None:
        assert self._storage_path is not None
        with self._storage_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                d = json.loads(line)
                self._entries.append(LedgerEntry(**d))