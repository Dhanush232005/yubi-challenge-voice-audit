"""Invariant I2: Audit ledger hash chain must detect tampering."""
import pytest
from dataclasses import replace
from src.core.audit_ledger import AuditLedger, LedgerEntry


@pytest.mark.invariant
def test_empty_ledger_is_valid():
    led = AuditLedger()
    ok, _ = led.verify()
    assert ok


@pytest.mark.invariant
def test_append_preserves_chain():
    led = AuditLedger()
    for i in range(50):
        led.append({"call_id": f"C{i}", "compliant": i % 2 == 0})
    ok, msg = led.verify()
    assert ok, msg
    assert len(led) == 50


@pytest.mark.invariant
def test_tampering_detected_payload():
    led = AuditLedger()
    for i in range(10):
        led.append({"call_id": f"C{i}"})
    # Tamper: replace entry 5 payload
    tampered = replace(led._entries[5], payload={"call_id": "HACKED"})
    led._entries[5] = tampered
    ok, msg = led.verify()
    assert not ok
    assert "5" in msg or "Tampered" in msg or "mismatch" in msg


@pytest.mark.invariant
def test_tampering_detected_prev_hash():
    led = AuditLedger()
    for i in range(10):
        led.append({"call_id": f"C{i}"})
    tampered = replace(led._entries[4], prev_hash="0" * 64)
    led._entries[4] = tampered
    ok, _ = led.verify()
    assert not ok


@pytest.mark.invariant
def test_reordering_detected():
    led = AuditLedger()
    for i in range(5):
        led.append({"call_id": f"C{i}"})
    led._entries[1], led._entries[2] = led._entries[2], led._entries[1]
    ok, _ = led.verify()
    assert not ok