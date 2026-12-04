from __future__ import annotations
"""Thin wrapper over `requests` that refuses to send anything but read-only
GET requests, and records every endpoint hit for transparency (written to
each run's endpoints_used.log). This is a deliberate guardrail, not just a
documentation promise: the tool has no code path that can call anything but
`get()`.
"""
import threading
import time

import requests

_SESSION = requests.Session()
_SESSION.headers.update({"User-Agent": "bacancy-datalabs-codebase-evaluator"})

_lock = threading.Lock()
_endpoint_log = []


def reset_endpoint_log():
    with _lock:
        _endpoint_log.clear()


def get_endpoint_log():
    with _lock:
        return list(_endpoint_log)


def get(url: str, *, headers: dict | None = None, params: dict | None = None,
        timeout: int = 60, retries: int = 3):
    last_exc = None
    for attempt in range(retries):
        try:
            resp = _SESSION.get(url, headers=headers, params=params, timeout=timeout)
        except requests.RequestException as exc:
            last_exc = exc
            time.sleep(min(2 ** attempt, 10))
            continue
        with _lock:
            _endpoint_log.append(f"GET {resp.url} -> {resp.status_code}")
        if resp.status_code == 429 or resp.status_code >= 500:
            retry_after = resp.headers.get("Retry-After")
            wait = float(retry_after) if retry_after else min(2 ** attempt, 15)
            time.sleep(wait)
            last_exc = RuntimeError(f"HTTP {resp.status_code} for {url}")
            continue
        return resp
    if last_exc:
        raise last_exc
    raise RuntimeError(f"Exhausted retries for GET {url}")
