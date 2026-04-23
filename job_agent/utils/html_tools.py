from __future__ import annotations

import html
import re


TAG_RE = re.compile(r"<[^>]+>")
SCRIPT_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)


def strip_html(value: str) -> str:
    cleaned = SCRIPT_RE.sub(" ", value or "")
    cleaned = re.sub(r"<br\s*/?>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"</p\s*>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = TAG_RE.sub(" ", cleaned)
    cleaned = html.unescape(cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n\s+", "\n", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def first_group(pattern: str, text: str, flags: int = re.IGNORECASE | re.DOTALL) -> str:
    match = re.search(pattern, text or "", flags)
    if not match:
        return ""
    return html.unescape(match.group(1)).strip()


def first_text(pattern: str, text: str, flags: int = re.IGNORECASE | re.DOTALL) -> str:
    return strip_html(first_group(pattern, text, flags))


def clean_url(value: str) -> str:
    return html.unescape((value or "").strip())

