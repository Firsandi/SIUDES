#!/usr/bin/env python3
"""SIUDES End-to-End Black-Box Functional Test Suite (UC-01 to UC-06).

Runs against the Nginx API Gateway (default: http://localhost:8081) using only
Python 3 standard library modules.
"""

from __future__ import annotations

import http.client
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

BASE_URL = os.environ.get("SIUDES_BASE_URL", "http://localhost:8081").rstrip("/")
HTTP_TIMEOUT = float(os.environ.get("SIUDES_HTTP_TIMEOUT", "10.0"))
WORKER_POLL_TIMEOUT = float(os.environ.get("SIUDES_WORKER_TIMEOUT", "15.0"))
SSE_TIMEOUT = float(os.environ.get("SIUDES_SSE_TIMEOUT", "15.0"))


@dataclass
class HttpResponse:
    status: int
    body: Any
    raw_text: str


def api_request(
    method: str,
    path: str,
    *,
    role: str | None = None,
    payload: dict[str, Any] | None = None,
    timeout: float = HTTP_TIMEOUT,
) -> HttpResponse:
    url = f"{BASE_URL}{path}"
    headers: dict[str, str] = {"Accept": "application/json"}
    if role is not None:
        headers["X-User-Role"] = role

    data: bytes | None = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return HttpResponse(status=resp.status, body=_try_json(raw), raw_text=raw)
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        return HttpResponse(status=err.code, body=_try_json(raw), raw_text=raw)


def _try_json(raw: str) -> Any:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def to_decimal(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def poll_invoice_by_event_id(
    event_id: str,
    *,
    status_filter: str = "UNPAID",
    timeout: float = WORKER_POLL_TIMEOUT,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last_error = "Invoice not found yet"
    while time.monotonic() < deadline:
        resp = api_request(
            "GET",
            f"/api/finance/invoices?status={urllib.parse.quote(status_filter)}",
            role="KASIR",
        )
        if resp.status == 200 and isinstance(resp.body, dict) and resp.body.get("success") is True:
            for inv in resp.body.get("data", []):
                if inv.get("event_id") == event_id:
                    return inv
        else:
            last_error = f"HTTP {resp.status}: {resp.raw_text}"
        time.sleep(0.3)

    raise AssertionError(
        f"Timeout ({timeout}s) waiting for invoice with event_id={event_id}. Last state: {last_error}"
    )


class SSEListener:
    """Minimal stdlib SSE client targeting GET /api/finance/stream."""

    def __init__(self, path: str, timeout: float = SSE_TIMEOUT) -> None:
        self.path = path
        self.timeout = timeout
        self.connected = threading.Event()
        self.stop_flag = threading.Event()
        self.events: list[dict[str, Any]] = []
        self.error: Exception | None = None
        self._conn: http.client.HTTPConnection | None = None
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()
        if not self.connected.wait(timeout=min(5.0, self.timeout)):
            if self.error:
                raise self.error
            raise AssertionError("SSE stream failed to connect within 5s")

    def stop(self) -> None:
        self.stop_flag.set()
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
        self._thread.join(timeout=2.0)

    def wait_for_invoice_event(
        self, invoice_code: str, expected_status: str, timeout: float = SSE_TIMEOUT
    ) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.error is not None:
                raise AssertionError(f"SSE listener error: {self.error}")
            for ev in list(self.events):
                if ev.get("event") != "invoice_updated":
                    continue
                payload = ev.get("json")
                if not isinstance(payload, dict):
                    continue
                data = payload.get("data")
                if (
                    payload.get("success") is True
                    and isinstance(data, dict)
                    and data.get("invoice_code") == invoice_code
                    and data.get("status") == expected_status
                ):
                    return ev
            time.sleep(0.1)
        raise AssertionError(
            f"Timeout ({timeout}s) waiting for SSE invoice_updated "
            f"(invoice_code={invoice_code}, status={expected_status}). "
            f"Received events: {self.events}"
        )

    def _run(self) -> None:
        parsed = urllib.parse.urlparse(BASE_URL)
        host = parsed.hostname or "localhost"
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        conn_cls = (
            http.client.HTTPSConnection
            if parsed.scheme == "https"
            else http.client.HTTPConnection
        )
        conn = conn_cls(host, port, timeout=self.timeout)
        self._conn = conn
        try:
            conn.request("GET", self.path, headers={"Accept": "text/event-stream"})
            resp = conn.getresponse()
            if resp.status != 200:
                body = resp.read().decode("utf-8", errors="replace")
                raise AssertionError(f"SSE endpoint returned HTTP {resp.status}: {body}")

            content_type = resp.getheader("Content-Type", "")
            if "text/event-stream" not in content_type.lower():
                raise AssertionError(f"Unexpected SSE Content-Type: {content_type}")

            self.connected.set()

            event_name: str | None = None
            data_lines: list[str] = []

            while not self.stop_flag.is_set():
                raw_line = resp.readline()
                if not raw_line:
                    break
                line = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")

                if line == "":
                    if data_lines:
                        raw_data = "\n".join(data_lines)
                        self.events.append(
                            {
                                "event": event_name or "message",
                                "data": raw_data,
                                "json": _try_json(raw_data),
                            }
                        )
                    event_name = None
                    data_lines = []
                    continue

                if line.startswith(":"):
                    continue
                if line.startswith("event:"):
                    event_name = line[len("event:") :].strip()
                elif line.startswith("data:"):
                    data_lines.append(line[len("data:") :].strip())
        except Exception as exc:
            if not self.stop_flag.is_set():
                self.error = exc
                self.connected.set()
        finally:
            try:
                conn.close()
            except Exception:
                pass


def run_suite() -> int:
    print(f"=== SIUDES Black-Box E2E Test Suite (Gateway: {BASE_URL}) ===\n")

    results: list[tuple[str, str, str]] = []
    ctx: dict[str, Any] = {}

    def record(code: str, title: str, detail: str) -> None:
        results.append((code, title, detail))
        print(f"[PASS] {code} - {title}")
        print(f"       {detail}\n")

    # ------------------------------------------------------------------
    # UC-01: Akses Master Data & RBAC
    # ------------------------------------------------------------------
    resp_no_role = api_request("GET", "/api/unit/master")
    assert resp_no_role.status == 401, f"Expected 401 without role, got {resp_no_role.status}: {resp_no_role.raw_text}"
    assert resp_no_role.body and resp_no_role.body.get("success") is False

    resp_bad_role = api_request("GET", "/api/unit/master", role="INVALID_ROLE")
    assert resp_bad_role.status == 403, f"Expected 403 for invalid role, got {resp_bad_role.status}: {resp_bad_role.raw_text}"
    assert resp_bad_role.body and resp_bad_role.body.get("success") is False

    resp_master = api_request("GET", "/api/unit/master", role="ADMIN_UNIT")
    assert resp_master.status == 200, f"Expected 200 for ADMIN_UNIT, got {resp_master.status}: {resp_master.raw_text}"
    assert resp_master.body and resp_master.body.get("success") is True

    master_data = resp_master.body["data"]
    tariffs = master_data.get("tariffs", [])
    customers = master_data.get("customers", [])

    tariff_map = {t["unit_type"]: to_decimal(t["tariff_rate"]) for t in tariffs}
    expected_units = {"AIR", "SAMPAH", "ALSINTAN"}
    assert set(tariff_map.keys()) == expected_units, f"Expected tariffs {expected_units}, got {set(tariff_map.keys())}"

    customer_codes = {c["customer_code"] for c in customers}
    expected_customers = {"PLG-001", "PLG-002", "PLG-003", "PLG-004", "PLG-005"}
    assert expected_customers.issubset(customer_codes), (
        f"Expected customers {expected_customers}, got {customer_codes}"
    )

    ctx["tariff_map"] = tariff_map
    record(
        "UC-01",
        "Akses Master Data & RBAC",
        f"No role=401, invalid role=403, ADMIN_UNIT=200; tariffs={sorted(tariff_map.keys())} "
        f"({', '.join(f'{k}={v}' for k, v in sorted(tariff_map.items()))}), "
        f"customers={sorted(expected_customers)} ditemukan.",
    )

    # ------------------------------------------------------------------
    # UC-02: Pencatatan Pemakaian Unit Usaha
    # ------------------------------------------------------------------
    test_customer = "PLG-001"
    test_unit = "AIR"
    test_usage = Decimal("12.50")
    expected_rate = tariff_map[test_unit]
    expected_total = (test_usage * expected_rate).quantize(Decimal("0.01"))

    resp_kasir_usage = api_request(
        "POST",
        "/api/unit/usage",
        role="KASIR",
        payload={"customer_code": test_customer, "unit_type": test_unit, "usage_amount": 10},
    )
    assert resp_kasir_usage.status == 403, (
        f"Expected 403 for KASIR on POST /api/unit/usage, got {resp_kasir_usage.status}: {resp_kasir_usage.raw_text}"
    )

    for invalid_amt in (0, -5):
        resp_invalid = api_request(
            "POST",
            "/api/unit/usage",
            role="ADMIN_UNIT",
            payload={"customer_code": test_customer, "unit_type": test_unit, "usage_amount": invalid_amt},
        )
        assert resp_invalid.status == 422, (
            f"Expected 422 for usage_amount={invalid_amt}, got {resp_invalid.status}: {resp_invalid.raw_text}"
        )

    resp_usage = api_request(
        "POST",
        "/api/unit/usage",
        role="ADMIN_UNIT",
        payload={
            "customer_code": test_customer,
            "unit_type": test_unit,
            "usage_amount": float(test_usage),
        },
    )
    assert resp_usage.status == 201, f"Expected 201 Created, got {resp_usage.status}: {resp_usage.raw_text}"
    assert resp_usage.body and resp_usage.body.get("success") is True

    usage_data = resp_usage.body["data"]
    event_id = usage_data.get("event_id")
    actual_total = to_decimal(usage_data.get("total_amount"))
    assert isinstance(event_id, str) and len(event_id) >= 32, f"Invalid event_id: {event_id}"
    assert actual_total == expected_total, (
        f"Precision mismatch: expected total_amount={expected_total}, got {actual_total}"
    )

    ctx["uc02_event_id"] = event_id
    ctx["uc02_unit"] = test_unit
    ctx["uc02_total"] = expected_total
    record(
        "UC-02",
        "Pencatatan Pemakaian Unit Usaha",
        f"KASIR=403, usage<=0=422, ADMIN_UNIT=201; event_id={event_id}, "
        f"{test_usage} x {expected_rate} = {actual_total}.",
    )

    # ------------------------------------------------------------------
    # UC-03: Pembuatan Tagihan Otomatis via RabbitMQ Worker
    # ------------------------------------------------------------------
    invoice = poll_invoice_by_event_id(event_id, status_filter="UNPAID")
    assert invoice["status"] == "UNPAID", f"Expected UNPAID, got {invoice['status']}"
    assert invoice["customer_code"] == test_customer
    assert invoice["unit_type"] == test_unit
    assert to_decimal(invoice["usage_amount"]) == test_usage
    assert to_decimal(invoice["tariff_rate"]) == expected_rate
    assert to_decimal(invoice["total_amount"]) == expected_total

    invoice_code = invoice["invoice_code"]
    ctx["uc03_invoice_code"] = invoice_code
    record(
        "UC-03",
        "Pembuatan Tagihan Otomatis via RabbitMQ Worker",
        f"Event {event_id} diproses billing-worker -> invoice_code={invoice_code}, "
        f"status=UNPAID, total_amount={to_decimal(invoice['total_amount'])}.",
    )

    # Ambil baseline summary sebelum pelunasan UC-04 untuk verifikasi delta di UC-05
    resp_summary_before = api_request("GET", "/api/finance/summary", role="KEPALA_DESA")
    assert resp_summary_before.status == 200, (
        f"Expected 200 for KEPALA_DESA summary before pay, got {resp_summary_before.status}"
    )
    summary_before = resp_summary_before.body["data"]
    before_rev = to_decimal(summary_before["total_revenue"])
    before_unpaid = to_decimal(summary_before["total_unpaid"])
    before_unit_paid = to_decimal(summary_before["by_unit"].get(test_unit, {}).get("paid", "0.00"))
    before_unit_unpaid = to_decimal(summary_before["by_unit"].get(test_unit, {}).get("unpaid", "0.00"))

    # ------------------------------------------------------------------
    # UC-04: Pelunasan Tagihan di Loket Kasir
    # ------------------------------------------------------------------
    resp_pay_admin = api_request(
        "POST", f"/api/finance/invoices/{invoice_code}/pay", role="ADMIN_UNIT"
    )
    assert resp_pay_admin.status == 403, (
        f"Expected 403 for ADMIN_UNIT pay, got {resp_pay_admin.status}: {resp_pay_admin.raw_text}"
    )

    resp_pay_ok = api_request(
        "POST", f"/api/finance/invoices/{invoice_code}/pay", role="KASIR"
    )
    assert resp_pay_ok.status == 200, (
        f"Expected 200 OK for KASIR pay, got {resp_pay_ok.status}: {resp_pay_ok.raw_text}"
    )
    assert resp_pay_ok.body and resp_pay_ok.body.get("success") is True
    pay_data = resp_pay_ok.body["data"]
    assert pay_data["invoice_code"] == invoice_code
    assert pay_data["status"] == "PAID"
    assert pay_data.get("paid_at"), "Expected non-null paid_at timestamp"

    resp_pay_dup = api_request(
        "POST", f"/api/finance/invoices/{invoice_code}/pay", role="KASIR"
    )
    assert resp_pay_dup.status == 409, (
        f"Expected 409 ALREADY_PAID on duplicate pay, got {resp_pay_dup.status}: {resp_pay_dup.raw_text}"
    )
    assert resp_pay_dup.body and resp_pay_dup.body.get("success") is False
    assert resp_pay_dup.body.get("error", {}).get("code") == "ALREADY_PAID", (
        f"Expected error.code=ALREADY_PAID, got {resp_pay_dup.body}"
    )

    record(
        "UC-04",
        "Pelunasan Tagihan di Loket Kasir",
        f"ADMIN_UNIT=403, KASIR=200 (invoice={invoice_code}, status=PAID, paid_at={pay_data['paid_at']}), "
        f"bayar ulang=409 ALREADY_PAID.",
    )

    # ------------------------------------------------------------------
    # UC-05: Konsolidasi Keuangan & Laporan Kepala Desa
    # ------------------------------------------------------------------
    resp_summary_after = api_request("GET", "/api/finance/summary", role="KEPALA_DESA")
    assert resp_summary_after.status == 200, (
        f"Expected 200 for KEPALA_DESA summary after pay, got {resp_summary_after.status}"
    )
    assert resp_summary_after.body and resp_summary_after.body.get("success") is True
    summary_after = resp_summary_after.body["data"]

    after_rev = to_decimal(summary_after["total_revenue"])
    after_unpaid = to_decimal(summary_after["total_unpaid"])
    after_unit_paid = to_decimal(summary_after["by_unit"].get(test_unit, {}).get("paid", "0.00"))
    after_unit_unpaid = to_decimal(summary_after["by_unit"].get(test_unit, {}).get("unpaid", "0.00"))

    assert after_rev == before_rev + expected_total, (
        f"total_revenue mismatch: before={before_rev}, expected_delta=+{expected_total}, after={after_rev}"
    )
    assert after_unpaid == before_unpaid - expected_total, (
        f"total_unpaid mismatch: before={before_unpaid}, expected_delta=-{expected_total}, after={after_unpaid}"
    )
    assert after_unit_paid == before_unit_paid + expected_total, (
        f"by_unit[{test_unit}].paid mismatch: before={before_unit_paid}, after={after_unit_paid}"
    )
    assert after_unit_unpaid == before_unit_unpaid - expected_total, (
        f"by_unit[{test_unit}].unpaid mismatch: before={before_unit_unpaid}, after={after_unit_unpaid}"
    )

    record(
        "UC-05",
        "Konsolidasi Keuangan & Laporan Kepala Desa",
        f"KEPALA_DESA=200; total_revenue {before_rev} -> {after_rev} (+{expected_total}), "
        f"total_unpaid {before_unpaid} -> {after_unpaid} (-{expected_total}), "
        f"by_unit[{test_unit}].paid={after_unit_paid}, unpaid={after_unit_unpaid}.",
    )

    # ------------------------------------------------------------------
    # UC-06: Real-Time SSE Stream
    # ------------------------------------------------------------------
    sse_usage_resp = api_request(
        "POST",
        "/api/unit/usage",
        role="ADMIN_UNIT",
        payload={"customer_code": "PLG-002", "unit_type": "SAMPAH", "usage_amount": 1},
    )
    assert sse_usage_resp.status == 201, (
        f"Failed creating setup usage for UC-06: {sse_usage_resp.status} {sse_usage_resp.raw_text}"
    )
    sse_event_id = sse_usage_resp.body["data"]["event_id"]
    sse_invoice = poll_invoice_by_event_id(sse_event_id, status_filter="UNPAID")
    sse_invoice_code = sse_invoice["invoice_code"]

    listener = SSEListener("/api/finance/stream?role=KEPALA_DESA", timeout=SSE_TIMEOUT)
    listener.start()
    try:
        # Beri jeda singkat agar asyncpg LISTEN terdaftar sebelum trigger NOTIFY
        time.sleep(0.4)
        trigger_start = time.monotonic()
        resp_sse_pay = api_request(
            "POST", f"/api/finance/invoices/{sse_invoice_code}/pay", role="KASIR"
        )
        assert resp_sse_pay.status == 200, (
            f"Expected 200 paying SSE test invoice {sse_invoice_code}, got {resp_sse_pay.status}"
        )

        received = listener.wait_for_invoice_event(sse_invoice_code, "PAID", timeout=SSE_TIMEOUT)
        latency_ms = int((time.monotonic() - trigger_start) * 1000)
    finally:
        listener.stop()

    record(
        "UC-06",
        "Real-Time SSE Stream",
        f"Klien SSE /api/finance/stream?role=KEPALA_DESA menerima event '{received['event']}' "
        f"untuk {sse_invoice_code} (status=PAID) secara real-time dalam ~{latency_ms} ms.",
    )

    print(f"=== RINGKASAN: {len(results)}/6 USE CASE PASS ===")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(run_suite())
    except AssertionError as exc:
        print(f"\n[FAIL] Assertion failed: {exc}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"\n[ERROR] Unexpected exception: {exc}", file=sys.stderr)
        sys.exit(2)
