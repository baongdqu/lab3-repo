#!/usr/bin/env python3
"""Small dependency-free traffic generator for the NT548 Lab 3 demo.

Run it against a port-forward of the api-gateway Service:
    python apps/scripts/load_test.py --base-url http://127.0.0.1:18080 --duration 60 --rps 8

The script never treats HTTP 4xx/5xx as a crash: it reports them per status code
so it can stay running while FAIL_RATE=1 is used to demonstrate alerts.
"""

from __future__ import annotations

import argparse
import collections
import concurrent.futures
import json
import time
import urllib.error
import urllib.request
from typing import Any


def _build_opener() -> urllib.request.OpenerDirector:
    # Ignore corporate/desktop HTTP proxy variables for cluster-local traffic.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _request(opener: urllib.request.OpenerDirector, base_url: str, index: int, timeout: float) -> tuple[int, str]:
    choice = index % 5
    if choice == 3:
        method = "POST"
        path = "/api/orders"
        payload = json.dumps({"product_id": (index % 4) + 1, "quantity": (index % 3) + 1}).encode()
        req = urllib.request.Request(
            base_url + path,
            data=payload,
            method=method,
            headers={"Content-Type": "application/json", "X-Request-Id": f"lab3-load-{index}"},
        )
    else:
        method = "GET"
        path = ["/api/products", "/api/products/1", "/api/orders", "", "/api/products?category=keyboard"][choice]
        req = urllib.request.Request(base_url + path, method=method, headers={"X-Request-Id": f"lab3-load-{index}"})
    try:
        with opener.open(req, timeout=timeout) as response:
            response.read()
            return response.status, path or "/"
    except urllib.error.HTTPError as exc:
        return exc.code, path or "/"
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        return 0, path or "/"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:18080")
    parser.add_argument("--duration", type=float, default=30.0, help="Seconds to generate traffic")
    parser.add_argument("--rps", type=float, default=5.0, help="Requests per second")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--timeout", type=float, default=5.0)
    parser.add_argument("--interval", type=float, default=5.0, help="Progress summary interval (0 disables)")
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")
    opener = _build_opener()
    total = max(1, int(args.duration * args.rps))
    status_counts: collections.Counter[int] = collections.Counter()
    path_errors: collections.Counter[str] = collections.Counter()
    started = time.monotonic()
    next_report = started + args.interval if args.interval > 0 else float("inf")
    print(f"[load_test] url={base_url} duration={args.duration}s rps={args.rps} total~{total}", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending: set[concurrent.futures.Future[tuple[int, str]]] = set()
        for index in range(total):
            target = started + index / args.rps
            delay = target - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            pending.add(pool.submit(_request, opener, base_url, index, args.timeout))
            done = {future for future in pending if future.done()}
            for future in done:
                pending.remove(future)
                status, path = future.result()
                status_counts[status] += 1
                if 400 <= status < 600:
                    path_errors[f"{status} {path}"] += 1
            now = time.monotonic()
            if now >= next_report:
                print(f"[load_test] elapsed={now - started:.0f}s sent={sum(status_counts.values())} status={dict(sorted(status_counts.items()))}", flush=True)
                next_report = now + args.interval
        for future in concurrent.futures.as_completed(pending):
            status, path = future.result()
            status_counts[status] += 1
            if 400 <= status < 600:
                path_errors[f"{status} {path}"] += 1
    elapsed = time.monotonic() - started
    print(f"[load_test] DONE elapsed={elapsed:.1f}s total={sum(status_counts.values())} status={dict(sorted(status_counts.items()))}", flush=True)
    if path_errors:
        print("[load_test] error responses:", dict(path_errors.most_common(8)), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
