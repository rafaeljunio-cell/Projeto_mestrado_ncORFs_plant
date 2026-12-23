"""Cliente HTTP mínimo, com repetição e identificação (User-Agent com e-mail)."""
from __future__ import annotations

import os
import time

import requests

from . import __version__


def _headers() -> dict:
    email = os.environ.get("CONTACT_EMAIL", "")
    return {"User-Agent": f"ncorf-pipeline/{__version__} (mailto:{email})" if email else f"ncorf-pipeline/{__version__}"}


def _request(url: str, params: dict | None, retries: int, backoff: float, timeout: int) -> requests.Response:
    last: Exception | None = None
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, headers=_headers(), timeout=timeout)
            if r.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {r.status_code}", response=r)
            r.raise_for_status()
            return r
        except (requests.RequestException, requests.HTTPError) as e:
            last = e
            status = getattr(getattr(e, "response", None), "status_code", None)
            if status and 400 <= status < 500 and status != 429:
                break  # erro do cliente (404 etc.): repetir não adianta
            time.sleep(backoff * (2 ** attempt))
    raise last  # type: ignore[misc]


def get_json(url: str, params: dict | None = None, retries: int = 3, backoff: float = 2.0, timeout: int = 60) -> dict:
    return _request(url, params, retries, backoff, timeout).json()


def get_bytes(url: str, params: dict | None = None, retries: int = 3, backoff: float = 2.0, timeout: int = 120) -> tuple[bytes, str]:
    r = _request(url, params, retries, backoff, timeout)
    return r.content, r.headers.get("Content-Type", "")
