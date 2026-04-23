from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any


DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/121.0 Safari/537.36"
    ),
    "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


@dataclass
class HttpResponse:
    url: str
    status: int
    text: str
    headers: dict[str, str]


class HttpError(RuntimeError):
    pass


def fetch_text(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
    pause_seconds: float = 0.0,
) -> HttpResponse:
    if pause_seconds:
        time.sleep(pause_seconds)
    merged_headers = dict(DEFAULT_HEADERS)
    if headers:
        merged_headers.update(headers)
    request = urllib.request.Request(url, headers=merged_headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            charset = response.headers.get_content_charset() or "utf-8"
            return HttpResponse(
                url=response.geturl(),
                status=response.status,
                text=raw.decode(charset, errors="replace"),
                headers=dict(response.headers.items()),
            )
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise HttpError(f"GET {url} failed with HTTP {exc.code}: {body[:300]}") from exc
    except urllib.error.URLError as exc:
        raise HttpError(f"GET {url} failed: {exc.reason}") from exc


def fetch_json(url: str, headers: dict[str, str] | None = None, timeout: int = 30) -> Any:
    response = fetch_text(url, headers=headers, timeout=timeout)
    return json.loads(response.text)


def build_url(base: str, params: dict[str, str | int | None]) -> str:
    clean_params = {key: value for key, value in params.items() if value is not None and value != ""}
    return f"{base}?{urllib.parse.urlencode(clean_params)}"


def post_json(
    url: str,
    access_token: str,
    payload: dict[str, Any],
    method: str = "POST",
    timeout: int = 30,
) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            if not raw:
                return {}
            return json.loads(raw.decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise HttpError(f"{method} {url} failed with HTTP {exc.code}: {body[:600]}") from exc


def post_public_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    timeout: int = 30,
) -> Any:
    data = json.dumps(payload).encode("utf-8")
    merged_headers = dict(DEFAULT_HEADERS)
    merged_headers.update(
        {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
    )
    if headers:
        merged_headers.update(headers)
    request = urllib.request.Request(url, data=data, headers=merged_headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            if not raw:
                return {}
            return json.loads(raw.decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise HttpError(f"POST {url} failed with HTTP {exc.code}: {body[:600]}") from exc
    except urllib.error.URLError as exc:
        raise HttpError(f"POST {url} failed: {exc.reason}") from exc


def get_json(
    url: str,
    access_token: str,
    timeout: int = 30,
) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            if not raw:
                return {}
            return json.loads(raw.decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise HttpError(f"GET {url} failed with HTTP {exc.code}: {body[:600]}") from exc
