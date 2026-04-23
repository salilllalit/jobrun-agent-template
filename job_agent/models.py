from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", value).strip()


def slugify_key(value: str | None) -> str:
    text = normalize_text(value).lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class ContactCandidate:
    label: str
    url: str
    kind: str = "search"

    def as_sheet_value(self) -> str:
        if self.url:
            return f"{self.label}: {self.url}"
        return self.label


@dataclass
class JobPost:
    title: str
    company: str
    location: str
    apply_url: str
    source: str
    description: str = ""
    posted_at: datetime | None = None
    posted_text: str = ""
    remote_status: str = ""
    source_url: str = ""
    visa_note: str = ""
    email_contact: str = ""
    email_context: str = ""
    gmail_draft_created: bool = False
    score: int = 0
    match_reasons: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    contacts: list[ContactCandidate] = field(default_factory=list)
    connection_note: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def combined_text(self) -> str:
        return normalize_text(
            " ".join(
                [
                    self.title,
                    self.company,
                    self.location,
                    self.remote_status,
                    self.description,
                    self.posted_text,
                ]
            )
        )

    def fingerprint(self) -> str:
        parsed = urlparse(self.apply_url or self.source_url)
        canonical_url = parsed._replace(query="", fragment="").geturl().rstrip("/")
        base = "|".join(
            [
                slugify_key(self.company),
                slugify_key(self.title),
                canonical_url.lower(),
            ]
        )
        return hashlib.sha256(base.encode("utf-8")).hexdigest()

    def company_title_key(self) -> str:
        return "|".join([slugify_key(self.company), slugify_key(self.title)])

    def posted_value(self) -> str:
        if self.posted_at:
            return self.posted_at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        return self.posted_text or "Unknown"

    def to_row(self, rank: int) -> list[str | int]:
        return [
            rank,
            self.title,
            self.company,
            self.location,
            self.remote_status,
            self.posted_value(),
            self.apply_url,
            self.source,
            self.visa_note,
            self.score,
            "; ".join(self.match_reasons),
            "\n".join(contact.as_sheet_value() for contact in self.contacts),
            self.connection_note,
            self.email_contact,
            "Yes" if self.gmail_draft_created else "No",
            "; ".join(self.notes),
        ]


@dataclass
class ResumeProfile:
    path: str
    text: str
    keywords: list[str]
    missing: bool = False


@dataclass
class LinkedInPeoplePost:
    title: str
    post_url: str
    snippet: str
    source_query: str
    posted_text: str = "Last 24 hours search filter"
    poster_name: str = ""
    poster_type: str = ""
    inferred_role: str = ""
    inferred_company: str = ""
    apply_url: str = ""
    email_contact: str = ""
    gmail_draft_created: bool = False
    score: int = 0
    match_reasons: list[str] = field(default_factory=list)
    similar_job: str = ""
    connection_note: str = ""
    notes: list[str] = field(default_factory=list)

    @property
    def combined_text(self) -> str:
        return normalize_text(" ".join([self.title, self.snippet, self.inferred_role, self.inferred_company]))

    def fingerprint(self) -> str:
        parsed = urlparse(self.post_url)
        canonical_url = parsed._replace(query="", fragment="").geturl().rstrip("/")
        return hashlib.sha256(canonical_url.lower().encode("utf-8")).hexdigest()

    def to_row(self, rank: int) -> list[str | int]:
        return [
            rank,
            self.score,
            self.inferred_role,
            self.inferred_company,
            self.poster_name,
            self.poster_type,
            self.posted_text,
            self.post_url,
            self.apply_url,
            self.email_contact,
            "Yes" if self.gmail_draft_created else "No",
            "; ".join(self.match_reasons),
            self.similar_job,
            self.connection_note,
            "; ".join(self.notes),
        ]
