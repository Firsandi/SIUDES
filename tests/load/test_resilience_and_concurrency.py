#!/usr/bin/env python3
"""SIUDES Concurrency (Race Condition) & Fault Tolerance (Crash Recovery) Test Suite.

Menggunakan hanya pustaka standar Python 3 (`concurrent.futures`, `urllib.request`,
`subprocess`, `threading`) terhadap Nginx API Gateway (default: http://localhost:8081).

Skenario yang diuji:
  1. Race Condition Kasir (20 Request Konkuren):
     - Membuat 1 transaksi pemakaian baru via POST /api/unit/usage (ADMIN_UNIT).
     - Menunggu billing-worker menghasilkan invoice UNPAID.
     - Menembakkan 20 request POST /api/finance/invoices/{invoice_code}/pay (KASIR)
       secara paralel serentak dengan ThreadPoolExecutor(max_workers=20) + Barrier(20).
     - Memverifikasi TEPAT 1 request mendapat HTTP 200 OK dan 19 request mendapat
       HTTP 409 ALREADY_PAID (tidak ada double payment).

  2. Fault Tolerance / Crash Recovery (`billing-worker`):
     - Menghentikan sementara container `billing-worker` (`docker compose stop billing-worker`).
     - Mengirim 5 transaksi POST /api/unit/usage saat worker mati dan memverifikasi
       unit-service tetap merespons HTTP 201 Created dengan cepat.
     - Menyalakan kembali container `billing-worker` (`docker compose start billing-worker`).
     - Memverifikasi seluruh 5 tagihan otomatis terbentuk tanpa ada pesan hilang
       atau duplikat, serta mengukur waktu pemulihan worker.
"""

from __future__ import annotations

import concurrent.futures
import json
import math
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

BASE_URL = os.environ.get("SIUDES_BASE_URL", "http://localhost:8081").rstrip("/")
HTTP_TIMEOUT = float(os.environ.get("SIUDES_HTTP_TIMEOUT", "15.0"))
WORKER_POLL_TIMEOUT = float(os.environ.get("SIUDES_WORKER_TIMEOUT", "30.0"))
REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass
class HttpResponse:
    status: int
    body: Any
    raw_text: str
    latency_ms: float


def _try_json(raw: str) -> Any:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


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
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return HttpResponse(status=resp.status, body=_try_json(raw), raw_text=raw, latency_ms=elapsed_ms)
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return HttpResponse(status=err.code, body=_try_json(raw), raw_text=raw, latency_ms=elapsed_ms)


def percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (pct / 100.0) * (len(sorted_values) - 1)
    lower = math.floor(rank)
    upper = math.ceil(rank)
    if lower == upper:
        return sorted_values[lower]
    weight = rank - lower
    return sorted_values[lower] + weight * (sorted_values[upper] - sorted_values[lower])


def fetch_invoices(*, status_filter: str | None = None) -> list[dict[str, Any]]:
    path = "/api/finance/invoices"
    if status_filter:
        path = f"{path}?status={status_filter}"
    resp = api_request("GET", path, role="KASIR")
    if resp.status != 200 or not isinstance(resp.body, dict) or not resp.body.get("success"):
        raise AssertionError(f"Gagal membaca {path}: HTTP {resp.status} -> {resp.raw_text}")
    data = resp.body.get("data")
    if not isinstance(data, list):
        raise AssertionError(f"Format data invoice tidak valid: {resp.raw_text}")
    return data


def poll_invoice_by_event_id(event_id: str, timeout: float = WORKER_POLL_TIMEOUT) -> dict[str, Any]:
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        invoices = fetch_invoices(status_filter="UNPAID")
        for inv in invoices:
            if inv.get("event_id") == event_id:
                return inv
        time.sleep(0.25)
    raise AssertionError(f"Timeout ({timeout:.1f}s) menunggu invoice untuk event_id={event_id}")


def run_docker_compose(args: list[str]) -> tuple[float, str]:
    cmd = ["docker", "compose", *args]
    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    elapsed_s = time.perf_counter() - t0
    if proc.returncode != 0:
        raise RuntimeError(
            f"Perintah `{' '.join(cmd)}` gagal (exit={proc.returncode}):\n"
            f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
        )
    return elapsed_s, (proc.stdout + proc.stderr).strip()


# ---------------------------------------------------------------------------
# Skenario 1: Uji Race Condition Kasir (20 Request Konkuren)
# ---------------------------------------------------------------------------


def test_cashier_race_condition(concurrency: int = 20) -> dict[str, Any]:
    print(f"[1/2] Menjalankan Uji Race Condition Kasir ({concurrency} Request Konkuren)...")

    # 1. Buat 1 transaksi pemakaian baru
    usage_resp = api_request(
        "POST",
        "/api/unit/usage",
        role="ADMIN_UNIT",
        payload={"customer_code": "PLG-001", "unit_type": "AIR", "usage_amount": 10.5},
    )
    if usage_resp.status != 201 or not isinstance(usage_resp.body, dict) or not usage_resp.body.get("success"):
        raise AssertionError(f"Gagal membuat usage untuk uji race condition: HTTP {usage_resp.status} {usage_resp.raw_text}")

    event_id = usage_resp.body["data"]["event_id"]
    invoice = poll_invoice_by_event_id(event_id)
    invoice_code = invoice["invoice_code"]
    print(f"      Invoice siap diuji: {invoice_code} (event_id={event_id}, status={invoice['status']})")

    # 2. Tembakkan 20 request pelunasan secara paralel serentak
    barrier = threading.Barrier(concurrency)

    def fire_payment(_idx: int) -> HttpResponse:
        barrier.wait(timeout=10.0)
        return api_request("POST", f"/api/finance/invoices/{invoice_code}/pay", role="KASIR")

    t_burst_start = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
        futures = [executor.submit(fire_payment, i) for i in range(concurrency)]
        responses = [fut.result() for fut in futures]
    burst_elapsed_ms = (time.perf_counter() - t_burst_start) * 1000.0

    # 3. Analisis hasil
    ok_200: list[HttpResponse] = []
    conflict_409_already_paid: list[HttpResponse] = []
    other_responses: list[HttpResponse] = []

    for r in responses:
        if (
            r.status == 200
            and isinstance(r.body, dict)
            and r.body.get("success") is True
            and r.body.get("data", {}).get("status") == "PAID"
        ):
            ok_200.append(r)
        elif (
            r.status == 409
            and isinstance(r.body, dict)
            and r.body.get("success") is False
            and r.body.get("error", {}).get("code") == "ALREADY_PAID"
        ):
            conflict_409_already_paid.append(r)
        else:
            other_responses.append(r)

    latencies = sorted(r.latency_ms for r in responses)
    avg_ms = sum(latencies) / len(latencies)
    p95_ms = percentile(latencies, 95)

    if len(ok_200) != 1 or len(conflict_409_already_paid) != concurrency - 1 or other_responses:
        details = [(r.status, r.raw_text[:120]) for r in other_responses]
        raise AssertionError(
            f"Race condition gagal! Ekspektasi 1x 200 OK & {concurrency - 1}x 409 ALREADY_PAID; "
            f"aktual: 200={len(ok_200)}, 409_ALREADY_PAID={len(conflict_409_already_paid)}, "
            f"lainnya={len(other_responses)} {details}"
        )

    # 4. Pastikan status akhir di database PAID dan hanya 1 baris
    all_invoices = fetch_invoices()
    matching = [inv for inv in all_invoices if inv.get("invoice_code") == invoice_code]
    if len(matching) != 1 or matching[0].get("status") != "PAID":
        raise AssertionError(f"Status akhir invoice tidak konsisten: {matching}")

    metrics = {
        "invoice_code": invoice_code,
        "event_id": event_id,
        "concurrency": concurrency,
        "http_200_count": len(ok_200),
        "http_409_already_paid_count": len(conflict_409_already_paid),
        "other_count": len(other_responses),
        "burst_total_ms": round(burst_elapsed_ms, 2),
        "avg_latency_ms": round(avg_ms, 2),
        "p95_latency_ms": round(p95_ms, 2),
        "max_latency_ms": round(latencies[-1], 2),
        "paid_at": ok_200[0].body["data"].get("paid_at"),
    }
    print(
        f"[PASS] Race Condition Kasir: 200 OK = {metrics['http_200_count']}, "
        f"409 ALREADY_PAID = {metrics['http_409_already_paid_count']}, "
        f"other = 0 | burst={metrics['burst_total_ms']}ms, "
        f"avg={metrics['avg_latency_ms']}ms, p95={metrics['p95_latency_ms']}ms, max={metrics['max_latency_ms']}ms\n"
    )
    return metrics


# ---------------------------------------------------------------------------
# Skenario 2: Uji Fault Tolerance / Crash Recovery (`billing-worker`)
# ---------------------------------------------------------------------------


def test_worker_crash_recovery(batch_size: int = 5) -> dict[str, Any]:
    print(f"[2/2] Menjalankan Uji Fault Tolerance / Crash Recovery (billing-worker, {batch_size} transaksi)...")

    stop_elapsed_s, _ = run_docker_compose(["stop", "billing-worker"])
    print(f"      billing-worker dihentikan ({stop_elapsed_s:.2f}s).")

    sent_events: list[str] = []
    api_latencies_ms: list[float] = []
    worker_restarted = False

    try:
        # Kirim 5 transaksi pemakaian saat billing-worker mati
        payloads = [
            {"customer_code": "PLG-001", "unit_type": "AIR", "usage_amount": 8.25},
            {"customer_code": "PLG-002", "unit_type": "SAMPAH", "usage_amount": 1},
            {"customer_code": "PLG-003", "unit_type": "ALSINTAN", "usage_amount": 2},
            {"customer_code": "PLG-004", "unit_type": "AIR", "usage_amount": 14.5},
            {"customer_code": "PLG-005", "unit_type": "SAMPAH", "usage_amount": 2},
        ][:batch_size]

        for idx, payload in enumerate(payloads, start=1):
            resp = api_request("POST", "/api/unit/usage", role="ADMIN_UNIT", payload=payload)
            if resp.status != 201 or not isinstance(resp.body, dict) or not resp.body.get("success"):
                raise AssertionError(
                    f"Transaksi #{idx} gagal saat worker mati: HTTP {resp.status} -> {resp.raw_text}"
                )
            event_id = resp.body["data"]["event_id"]
            sent_events.append(event_id)
            api_latencies_ms.append(resp.latency_ms)

        print(
            f"      {len(sent_events)}/{batch_size} transaksi POST /api/unit/usage sukses 201 Created saat worker mati "
            f"(avg={sum(api_latencies_ms)/len(api_latencies_ms):.2f}ms, max={max(api_latencies_ms):.2f}ms)."
        )

        # Pastikan belum ada invoice dari batch ini yang terbentuk ketika worker mati
        before_recovery = fetch_invoices()
        found_while_down = [inv for inv in before_recovery if inv.get("event_id") in sent_events]
        if found_while_down:
            raise AssertionError(
                f"Seharusnya 0 invoice terbentuk saat billing-worker mati, ditemukan {len(found_while_down)}"
            )
        print("      Verifikasi saat worker mati: 0/5 invoice terbentuk (pesan aman antre di RabbitMQ).")

        # Nyalakan kembali billing-worker dan ukur waktu pemulihan
        t_recovery_start = time.perf_counter()
        start_elapsed_s, _ = run_docker_compose(["start", "billing-worker"])
        worker_restarted = True

        deadline = time.perf_counter() + WORKER_POLL_TIMEOUT
        recovered_invoices: list[dict[str, Any]] = []
        while time.perf_counter() < deadline:
            all_invoices = fetch_invoices()
            recovered_invoices = [inv for inv in all_invoices if inv.get("event_id") in sent_events]
            unique_events = {inv["event_id"] for inv in recovered_invoices}
            if len(unique_events) == batch_size:
                break
            time.sleep(0.25)
        else:
            missing = set(sent_events) - {inv["event_id"] for inv in recovered_invoices}
            raise AssertionError(
                f"Timeout ({WORKER_POLL_TIMEOUT:.1f}s) menunggu recovery worker. Event hilang: {missing}"
            )

        total_recovery_s = time.perf_counter() - t_recovery_start
        drain_after_start_s = max(0.0, total_recovery_s - start_elapsed_s)

        # Tunggu sejenak lalu cek ulang untuk memastikan tidak ada duplikasi pesan
        time.sleep(1.5)
        final_invoices = [inv for inv in fetch_invoices() if inv.get("event_id") in sent_events]
        counts_per_event: dict[str, int] = {}
        for inv in final_invoices:
            eid = inv["event_id"]
            counts_per_event[eid] = counts_per_event.get(eid, 0) + 1

        duplicates = {eid: cnt for eid, cnt in counts_per_event.items() if cnt != 1}
        if len(counts_per_event) != batch_size or duplicates:
            raise AssertionError(
                f"Ditemukan ketidakkonsistenan setelah recovery: total={len(final_invoices)}, duplicates={duplicates}"
            )

        invoice_codes = [inv["invoice_code"] for inv in final_invoices]
        lat_sorted = sorted(api_latencies_ms)
        metrics = {
            "batch_size": batch_size,
            "api_201_count_while_down": len(sent_events),
            "api_avg_latency_ms": round(sum(lat_sorted) / len(lat_sorted), 2),
            "api_p95_latency_ms": round(percentile(lat_sorted, 95), 2),
            "api_max_latency_ms": round(lat_sorted[-1], 2),
            "invoices_while_down": len(found_while_down),
            "worker_stop_time_s": round(stop_elapsed_s, 2),
            "worker_start_time_s": round(start_elapsed_s, 2),
            "drain_after_start_s": round(drain_after_start_s, 2),
            "total_recovery_time_s": round(total_recovery_s, 2),
            "recovered_unique_count": len(counts_per_event),
            "duplicate_count": len(duplicates),
            "invoice_codes": invoice_codes,
        }
        print(
            f"[PASS] Crash Recovery billing-worker: {metrics['recovered_unique_count']}/{batch_size} invoice terbentuk "
            f"(0 hilang, 0 ganda) | total_recovery={metrics['total_recovery_time_s']}s "
            f"(docker_start={metrics['worker_start_time_s']}s, drain={metrics['drain_after_start_s']}s)\n"
        )
        return metrics
    finally:
        if not worker_restarted:
            try:
                run_docker_compose(["start", "billing-worker"])
            except Exception as exc:  # noqa: BLE001
                print(f"[WARN] Gagal menyalakan kembali billing-worker di finally: {exc}", file=sys.stderr)


def main() -> int:
    print(f"=== SIUDES Concurrency & Resilience Test Suite (Gateway: {BASE_URL}) ===\n")
    try:
        race_metrics = test_cashier_race_condition(concurrency=20)
        recovery_metrics = test_worker_crash_recovery(batch_size=5)
    except Exception as exc:  # noqa: BLE001
        print(f"\n[FAIL] Pengujian gagal: {exc}", file=sys.stderr)
        return 1

    print("=== RINGKASAN METRIK (JSON) ===")
    print(json.dumps({"race_condition": race_metrics, "crash_recovery": recovery_metrics}, indent=2))
    print("\n=== RINGKASAN: 2/2 PENGUJIAN NON-FUNGSIONAL PASS ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
