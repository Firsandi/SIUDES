#!/usr/bin/env python3
"""SIUDES Mixed-Workload Load Test (Locust + Python stdlib fallback runner).

Mensimulasikan beban campuran terhadap Nginx API Gateway (default: http://localhost:8081):
  1. POST /api/unit/usage          [Role: ADMIN_UNIT]   (bobot 2)
  2. GET  /api/finance/invoices    [Role: KASIR]        (bobot 3)
  3. GET  /api/finance/summary     [Role: KEPALA_DESA]  (bobot 2)

Cara menjalankan dengan Locust CLI (jika terpasang):
  locust -f tests/load/locustfile.py --headless -u 30 -r 10 -t 20s --host http://localhost:8081

Cara menjalankan dengan fallback runner Python stdlib (tanpa dependency eksternal):
  python3 tests/load/locustfile.py --host http://localhost:8081 --users 30 --duration 20
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import os
import random
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

DEFAULT_HOST = os.environ.get("SIUDES_BASE_URL", "http://localhost:8081").rstrip("/")

CUSTOMERS = ["PLG-001", "PLG-002", "PLG-003", "PLG-004", "PLG-005"]
UNIT_USAGE_PROFILES: list[tuple[str, tuple[float, float]]] = [
    ("AIR", (5.0, 25.0)),
    ("SAMPAH", (1.0, 3.0)),
    ("ALSINTAN", (1.0, 6.0)),
]


def build_usage_payload() -> dict[str, Any]:
    unit_type, (low, high) = random.choice(UNIT_USAGE_PROFILES)
    if unit_type == "AIR":
        amount = round(random.uniform(low, high), 2)
    else:
        amount = float(random.randint(int(low), int(high)))
    return {
        "customer_code": random.choice(CUSTOMERS),
        "unit_type": unit_type,
        "usage_amount": amount,
    }


try:
    from locust import HttpUser, between, task  # type: ignore[import-not-found]

    LOCUST_AVAILABLE = True
except ImportError:
    LOCUST_AVAILABLE = False

    class HttpUser:  # type: ignore[no-redef]
        abstract = True
        host = DEFAULT_HOST

    def between(min_wait: float, max_wait: float):  # type: ignore[no-redef]
        return lambda _self: random.uniform(min_wait, max_wait)

    def task(weight: int = 1):  # type: ignore[no-redef]
        def decorator(func):
            func._locust_weight = weight
            return func

        return decorator


class SiudesMixedLoadUser(HttpUser):
    """Virtual user yang menjalankan beban campuran lintas role SIUDES."""

    host = DEFAULT_HOST
    wait_time = between(0.2, 0.8)

    @task(2)
    def record_unit_usage(self) -> None:
        payload = build_usage_payload()
        headers = {
            "X-User-Role": "ADMIN_UNIT",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        with self.client.post(
            "/api/unit/usage",
            json=payload,
            headers=headers,
            name="POST /api/unit/usage [ADMIN_UNIT]",
            catch_response=True,
        ) as resp:
            if resp.status_code != 201:
                resp.failure(f"Expected 201, got {resp.status_code}: {resp.text[:160]}")
                return
            try:
                body = resp.json()
            except ValueError as exc:
                resp.failure(f"Invalid JSON: {exc}")
                return
            if not body.get("success"):
                resp.failure(f"Response success=false: {body}")
            else:
                resp.success()

    @task(3)
    def list_finance_invoices(self) -> None:
        path = "/api/finance/invoices?status=UNPAID" if random.random() < 0.5 else "/api/finance/invoices"
        headers = {
            "X-User-Role": "KASIR",
            "Accept": "application/json",
        }
        with self.client.get(
            path,
            headers=headers,
            name="GET /api/finance/invoices [KASIR]",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"Expected 200, got {resp.status_code}: {resp.text[:160]}")
                return
            try:
                body = resp.json()
            except ValueError as exc:
                resp.failure(f"Invalid JSON: {exc}")
                return
            if not body.get("success") or not isinstance(body.get("data"), list):
                resp.failure(f"Unexpected payload: {str(body)[:160]}")
            else:
                resp.success()

    @task(2)
    def view_finance_summary(self) -> None:
        headers = {
            "X-User-Role": "KEPALA_DESA",
            "Accept": "application/json",
        }
        with self.client.get(
            "/api/finance/summary",
            headers=headers,
            name="GET /api/finance/summary [KEPALA_DESA]",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"Expected 200, got {resp.status_code}: {resp.text[:160]}")
                return
            try:
                body = resp.json()
            except ValueError as exc:
                resp.failure(f"Invalid JSON: {exc}")
                return
            if not body.get("success") or not isinstance(body.get("data"), dict):
                resp.failure(f"Unexpected payload: {str(body)[:160]}")
            else:
                resp.success()


# ---------------------------------------------------------------------------
# Fallback Headless Load Runner (Python stdlib, digunakan jika binary locust
# belum terpasang di host)
# ---------------------------------------------------------------------------


@dataclass
class EndpointStats:
    name: str
    latencies_ms: list[float] = field(default_factory=list)
    success_count: int = 0
    failure_count: int = 0
    errors: dict[str, int] = field(default_factory=dict)

    def record(self, latency_ms: float, ok: bool, error_key: str | None = None) -> None:
        self.latencies_ms.append(latency_ms)
        if ok:
            self.success_count += 1
        else:
            self.failure_count += 1
            key = error_key or "unknown_error"
            self.errors[key] = self.errors.get(key, 0) + 1

    @property
    def total(self) -> int:
        return self.success_count + self.failure_count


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


def _execute_http_request(
    base_url: str,
    method: str,
    path: str,
    role: str,
    expected_status: int,
    payload: dict[str, Any] | None,
    timeout: float,
) -> tuple[float, bool, str | None]:
    url = f"{base_url}{path}"
    headers = {
        "X-User-Role": role,
        "Accept": "application/json",
    }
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
            status = resp.status
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return elapsed_ms, False, f"HTTP {err.code}"
    except Exception as exc:  # noqa: BLE001
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return elapsed_ms, False, f"{type(exc).__name__}: {exc}"

    if status != expected_status:
        return elapsed_ms, False, f"HTTP {status} (expected {expected_status})"

    try:
        body = json.loads(raw)
    except json.JSONDecodeError:
        return elapsed_ms, False, "Invalid JSON"

    if not body.get("success"):
        return elapsed_ms, False, "success=false"

    return elapsed_ms, True, None


def run_fallback_load_test(
    host: str,
    users: int,
    duration_s: float,
    min_wait: float,
    max_wait: float,
    timeout: float,
) -> int:
    base_url = host.rstrip("/")
    weighted_tasks: list[tuple[str, str, str, str, int, bool]] = [
        # (name, method, path_template, role, expected_status, has_usage_payload)
        ("POST /api/unit/usage [ADMIN_UNIT]", "POST", "/api/unit/usage", "ADMIN_UNIT", 201, True),
        ("POST /api/unit/usage [ADMIN_UNIT]", "POST", "/api/unit/usage", "ADMIN_UNIT", 201, True),
        ("GET /api/finance/invoices [KASIR]", "GET", "/api/finance/invoices", "KASIR", 200, False),
        ("GET /api/finance/invoices [KASIR]", "GET", "/api/finance/invoices?status=UNPAID", "KASIR", 200, False),
        ("GET /api/finance/invoices [KASIR]", "GET", "/api/finance/invoices", "KASIR", 200, False),
        ("GET /api/finance/summary [KEPALA_DESA]", "GET", "/api/finance/summary", "KEPALA_DESA", 200, False),
        ("GET /api/finance/summary [KEPALA_DESA]", "GET", "/api/finance/summary", "KEPALA_DESA", 200, False),
    ]

    stats_by_name: dict[str, EndpointStats] = {
        "POST /api/unit/usage [ADMIN_UNIT]": EndpointStats("POST /api/unit/usage [ADMIN_UNIT]"),
        "GET /api/finance/invoices [KASIR]": EndpointStats("GET /api/finance/invoices [KASIR]"),
        "GET /api/finance/summary [KEPALA_DESA]": EndpointStats("GET /api/finance/summary [KEPALA_DESA]"),
    }
    lock = threading.Lock()
    stop_event = threading.Event()

    def worker_loop(worker_id: int) -> None:
        # Stagger start sedikit agar menyerupai ramp-up natural
        time.sleep(min(0.05 * worker_id, 1.5))
        while not stop_event.is_set():
            name, method, path, role, expected_status, is_usage = random.choice(weighted_tasks)
            payload = build_usage_payload() if is_usage else None
            latency_ms, ok, err = _execute_http_request(
                base_url=base_url,
                method=method,
                path=path,
                role=role,
                expected_status=expected_status,
                payload=payload,
                timeout=timeout,
            )
            with lock:
                stats_by_name[name].record(latency_ms, ok, err)

            wait_s = random.uniform(min_wait, max_wait)
            if stop_event.wait(wait_s):
                break

    print(
        f"=== SIUDES Mixed-Workload Load Test (Python stdlib fallback runner) ===\n"
        f"Target Host   : {base_url}\n"
        f"Virtual Users : {users}\n"
        f"Duration      : {duration_s:.1f} s\n"
        f"Think Time    : {min_wait:.2f}s - {max_wait:.2f}s\n"
    )

    t_start = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=users) as executor:
        futures = [executor.submit(worker_loop, idx) for idx in range(users)]
        time.sleep(duration_s)
        stop_event.set()
        for fut in futures:
            fut.result()
    elapsed_s = time.perf_counter() - t_start

    all_latencies: list[float] = []
    total_reqs = 0
    total_fails = 0
    all_errors: dict[str, int] = {}

    header = (
        f"{'Endpoint':<40} | {'Reqs':>6} | {'Fail':>5} | {'Err%':>6} | "
        f"{'RPS':>7} | {'Avg(ms)':>8} | {'p50(ms)':>8} | {'p95(ms)':>8} | {'Max(ms)':>8}"
    )
    sep = "-" * len(header)
    print(header)
    print(sep)

    for name, st in stats_by_name.items():
        lat_sorted = sorted(st.latencies_ms)
        all_latencies.extend(st.latencies_ms)
        total_reqs += st.total
        total_fails += st.failure_count
        for k, v in st.errors.items():
            all_errors[k] = all_errors.get(k, 0) + v

        avg_ms = sum(lat_sorted) / len(lat_sorted) if lat_sorted else 0.0
        p50_ms = percentile(lat_sorted, 50)
        p95_ms = percentile(lat_sorted, 95)
        max_ms = lat_sorted[-1] if lat_sorted else 0.0
        err_pct = (st.failure_count / st.total * 100.0) if st.total else 0.0
        rps = st.total / elapsed_s if elapsed_s > 0 else 0.0
        print(
            f"{name:<40} | {st.total:>6} | {st.failure_count:>5} | {err_pct:>5.2f}% | "
            f"{rps:>7.2f} | {avg_ms:>8.2f} | {p50_ms:>8.2f} | {p95_ms:>8.2f} | {max_ms:>8.2f}"
        )

    print(sep)
    all_sorted = sorted(all_latencies)
    tot_avg = sum(all_sorted) / len(all_sorted) if all_sorted else 0.0
    tot_p50 = percentile(all_sorted, 50)
    tot_p95 = percentile(all_sorted, 95)
    tot_p99 = percentile(all_sorted, 99)
    tot_max = all_sorted[-1] if all_sorted else 0.0
    tot_err_pct = (total_fails / total_reqs * 100.0) if total_reqs else 0.0
    tot_rps = total_reqs / elapsed_s if elapsed_s > 0 else 0.0

    print(
        f"{'AGGREGATED TOTAL':<40} | {total_reqs:>6} | {total_fails:>5} | {tot_err_pct:>5.2f}% | "
        f"{tot_rps:>7.2f} | {tot_avg:>8.2f} | {tot_p50:>8.2f} | {tot_p95:>8.2f} | {tot_max:>8.2f}"
    )
    print(f"\nElapsed: {elapsed_s:.2f}s | p99: {tot_p99:.2f}ms | Error Rate: {tot_err_pct:.2f}%")

    if all_errors:
        print("\nError Breakdown:")
        for err_key, count in sorted(all_errors.items(), key=lambda x: -x[1]):
            print(f"  - {err_key}: {count}")

    return 0 if total_fails == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="SIUDES Mixed Load Test Runner")
    parser.add_argument("--host", default=DEFAULT_HOST, help="Target API Gateway URL")
    parser.add_argument("-u", "--users", type=int, default=30, help="Concurrent virtual users")
    parser.add_argument("-t", "--duration", type=float, default=20.0, help="Test duration in seconds")
    parser.add_argument("--min-wait", type=float, default=0.2, help="Min think time between requests (s)")
    parser.add_argument("--max-wait", type=float, default=0.8, help="Max think time between requests (s)")
    parser.add_argument("--timeout", type=float, default=15.0, help="Per-request HTTP timeout (s)")
    args = parser.parse_args()

    return run_fallback_load_test(
        host=args.host,
        users=args.users,
        duration_s=args.duration,
        min_wait=args.min_wait,
        max_wait=args.max_wait,
        timeout=args.timeout,
    )


if __name__ == "__main__":
    sys.exit(main())
