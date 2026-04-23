from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from .models import JobPost, slugify_key


ROLE_INCLUDE_RE = re.compile(
    r"\b("
    r"product manager|"
    r"senior product manager|"
    r"sr\.?\s+product manager|"
    r"lead product manager|"
    r"principal product manager|"
    r"group product manager|"
    r"technical product manager|"
    r"platform product manager|"
    r"growth product manager|"
    r"ai product manager|"
    r"data product manager|"
    r"e-?commerce product manager|"
    r"marketplace product manager|"
    r"consumer product manager"
    r")\b",
    re.IGNORECASE,
)

ROLE_EXCLUDE_RE = re.compile(
    r"\b("
    r"program manager|"
    r"project manager|"
    r"product marketing|"
    r"marketing manager|"
    r"scrum master|"
    r"owner|"
    r"internship|"
    r"intern\b|"
    r"contractor"
    r")\b",
    re.IGNORECASE,
)

VISA_EXCLUDE_PATTERNS = [
    re.compile(r"\b(no|not|cannot|can not|can't|unable to|will not|does not|do not)\b.{0,80}\b(sponsor|sponsorship|visa|h-?1b|employment visa)\b", re.IGNORECASE),
    re.compile(r"\b(sponsor|sponsorship|visa|h-?1b|employment visa)\b.{0,80}\b(no|not|cannot|can not|can't|unable to|will not|does not|do not)\b", re.IGNORECASE),
    re.compile(r"\bauthorized to work\b.{0,120}\bwithout\b.{0,40}\b(sponsor|sponsorship)\b", re.IGNORECASE),
    re.compile(r"\brequire sponsorship\b.{0,80}\bwill not be considered\b", re.IGNORECASE),
]

VISA_POSITIVE_RE = re.compile(
    r"\b(visa sponsorship|h-?1b sponsorship|sponsor employment visas|will sponsor|open to sponsorship)\b",
    re.IGNORECASE,
)


def is_relevant_role(job: JobPost) -> bool:
    title = job.title or ""
    if ROLE_EXCLUDE_RE.search(title):
        return False
    return bool(ROLE_INCLUDE_RE.search(title))


def company_excluded(job: JobPost, excluded: list[str]) -> bool:
    company_key = slugify_key(job.company)
    return any(slugify_key(company) in company_key for company in excluded)


def location_allowed(job: JobPost, include_terms: list[str]) -> bool:
    location = f"{job.location} {job.remote_status}".lower()
    if not location.strip():
        return False

    remote = "remote" in location
    if remote:
        non_us_remote_terms = ["emea", "europe", "canada only", "uk", "united kingdom", "india"]
        if any(term in location for term in non_us_remote_terms) and not any(
            us_term in location for us_term in ["us", "u.s.", "usa", "united states", "north america"]
        ):
            return False
        return True

    return any(term.lower() in location for term in include_terms)


def visa_allowed(job: JobPost) -> bool:
    text = job.combined_text
    return not any(pattern.search(text) for pattern in VISA_EXCLUDE_PATTERNS)


def visa_note(job: JobPost) -> str:
    text = job.combined_text
    if any(pattern.search(text) for pattern in VISA_EXCLUDE_PATTERNS):
        return "Excluded: says no sponsorship"
    if VISA_POSITIVE_RE.search(text):
        return "Positive: sponsorship language found"
    return "Not stated"


def freshness_allowed(
    job: JobPost,
    freshness_hours: int,
    allow_uncertain: bool,
    now: datetime | None = None,
) -> bool:
    now = now or datetime.now(timezone.utc)
    if not job.posted_at:
        if allow_uncertain:
            job.notes.append("Freshness uncertain")
            return True
        return False

    posted = job.posted_at
    if posted.tzinfo is None:
        posted = posted.replace(tzinfo=timezone.utc)
    return posted >= now - timedelta(hours=freshness_hours)


def filter_jobs(
    jobs: list[JobPost],
    settings: dict,
    now: datetime | None = None,
    freshness_hours_override: int | None = None,
    allow_uncertain_override: bool | None = None,
) -> tuple[list[JobPost], list[str]]:
    warnings: list[str] = []
    search = settings["search"]
    base_freshness_hours = int(search.get("freshness_hours", 24))
    freshness_hours = freshness_hours_override or base_freshness_hours
    allow_uncertain = (
        allow_uncertain_override
        if allow_uncertain_override is not None
        else bool(search.get("allow_uncertain_freshness", False))
    )
    now = now or datetime.now(timezone.utc)
    kept: list[JobPost] = []

    for job in jobs:
        if not is_relevant_role(job):
            continue
        if company_excluded(job, search.get("exclude_companies", [])):
            continue
        if not location_allowed(job, search.get("include_locations", [])):
            continue
        if not visa_allowed(job):
            continue
        if not freshness_allowed(
            job,
            freshness_hours,
            allow_uncertain,
            now=now,
        ):
            continue
        mark_freshness_bucket(job, base_freshness_hours, now)
        job.visa_note = visa_note(job)
        kept.append(job)

    if not kept and jobs:
        warnings.append("No jobs survived filtering; check source freshness/date availability.")
    return kept, warnings


def mark_freshness_bucket(job: JobPost, base_freshness_hours: int, now: datetime) -> None:
    if not job.posted_at:
        job.raw["freshness_bucket"] = "uncertain"
        return
    posted = job.posted_at
    if posted.tzinfo is None:
        posted = posted.replace(tzinfo=timezone.utc)
    if posted >= now - timedelta(hours=base_freshness_hours):
        job.raw["freshness_bucket"] = "fresh"
        return
    job.raw["freshness_bucket"] = "backfill"
    note = f"Backfill: older than {base_freshness_hours}h"
    if note not in job.notes:
        job.notes.append(note)
