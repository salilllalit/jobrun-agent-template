from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from .models import ResumeProfile


COMMON_WORDS = {
    "about",
    "across",
    "after",
    "also",
    "and",
    "are",
    "business",
    "com",
    "company",
    "data",
    "for",
    "from",
    "has",
    "have",
    "into",
    "led",
    "manager",
    "management",
    "more",
    "new",
    "product",
    "products",
    "project",
    "role",
    "team",
    "teams",
    "that",
    "the",
    "this",
    "using",
    "with",
    "work",
}

IMPORTANT_TERMS = {
    "marketplace",
    "ecommerce",
    "consumer",
    "platform",
    "growth",
    "analytics",
    "experimentation",
    "ai",
    "ml",
    "machine",
    "learning",
    "personalization",
    "recommendation",
    "payments",
    "seller",
    "buyer",
    "merchant",
    "retention",
    "conversion",
    "roadmap",
    "strategy",
    "launch",
    "saas",
    "api",
}


def load_resume_profile(path: Path, fallback_path: Path | None = None) -> ResumeProfile:
    if not path.exists():
        fallback_text = read_fallback_text(fallback_path)
        if fallback_text:
            return ResumeProfile(path=str(fallback_path), text=fallback_text, keywords=extract_keywords(fallback_text), missing=False)
        return ResumeProfile(path=str(path), text="", keywords=[], missing=True)

    try:
        from pypdf import PdfReader
    except Exception as exc:  # pragma: no cover - environment dependent
        raise RuntimeError("pypdf is required to parse the resume PDF. Install requirements.txt.") from exc

    reader = PdfReader(str(path))
    pages = []
    for page in reader.pages:
        pages.append(page.extract_text() or "")
    text = "\n".join(pages).strip()
    if not text:
        fallback_text = read_fallback_text(fallback_path)
        if fallback_text:
            return ResumeProfile(path=str(fallback_path), text=fallback_text, keywords=extract_keywords(fallback_text), missing=False)
    return ResumeProfile(path=str(path), text=text, keywords=extract_keywords(text), missing=False)


def read_fallback_text(path: Path | None) -> str:
    if not path or not path.exists():
        return ""
    return path.read_text(encoding="utf-8").strip()


def extract_keywords(text: str, limit: int = 80) -> list[str]:
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9+\-]{2,}", text.lower())
    counts = Counter(
        word
        for word in words
        if word not in COMMON_WORDS and not word.isdigit() and len(word) <= 28
    )

    boosted = Counter()
    for term in IMPORTANT_TERMS:
        if term in text.lower():
            boosted[term] += 8

    counts.update(boosted)
    return [word for word, _ in counts.most_common(limit)]
