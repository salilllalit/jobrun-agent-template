from __future__ import annotations

import re

from .models import JobPost, ResumeProfile


SENIORITY_TERMS = ["senior", "sr.", "lead", "principal", "group"]


def score_jobs(jobs: list[JobPost], profile: ResumeProfile, settings: dict) -> list[JobPost]:
    for job in jobs:
        job.score, job.match_reasons = score_job(job, profile, settings)
    return sorted(jobs, key=lambda item: item.score, reverse=True)


def score_job(job: JobPost, profile: ResumeProfile, settings: dict) -> tuple[int, list[str]]:
    title = job.title.lower()
    text = job.combined_text.lower()
    search = settings["search"]
    score = 0
    reasons: list[str] = []

    if "product manager" in title:
        score += 28
        reasons.append("Product Manager title match")
    if any(term in title for term in SENIORITY_TERMS):
        score += 10
        reasons.append("Adjacent/senior PM level")
    if "technical" in title or "platform" in title:
        score += 4
        reasons.append("Technical/platform PM angle")

    tier_1_hits = [term for term in search.get("tier_1_terms", []) if term.lower() in text]
    if tier_1_hits:
        score += min(24, 8 + 4 * len(set(tier_1_hits)))
        reasons.append(f"Tier 1 domain: {', '.join(sorted(set(tier_1_hits))[:4])}")

    tier_2_hits = [term for term in search.get("tier_2_terms", []) if term.lower() in text]
    if tier_2_hits:
        score += min(14, 5 + 3 * len(set(tier_2_hits)))
        reasons.append(f"Tier 2 domain: {', '.join(sorted(set(tier_2_hits))[:4])}")

    keyword_hits = resume_keyword_hits(text, profile.keywords)
    if keyword_hits:
        score += min(18, 3 * len(keyword_hits))
        reasons.append(f"Resume keyword overlap: {', '.join(keyword_hits[:5])}")

    location = f"{job.location} {job.remote_status}".lower()
    if "remote" in location:
        score += 5
        reasons.append("Remote-compatible")
    elif any(term in location for term in ["washington", "seattle", "bellevue", "california", "san francisco", "los angeles", "san jose"]):
        score += 4
        reasons.append("Preferred state/location")

    if "Positive:" in job.visa_note:
        score += 4
        reasons.append("Visa sponsorship language found")
    elif job.visa_note == "Not stated":
        score += 1
        reasons.append("No visa exclusion found")

    freshness_bucket = job.raw.get("freshness_bucket")
    if freshness_bucket == "fresh":
        score += 3
        reasons.append("Posted in last 24h")
    elif freshness_bucket == "backfill":
        score += 1
        reasons.append("Backfill posting")
    elif job.posted_at:
        score += 1
        reasons.append("Posting date available")

    return min(score, 100), reasons


def resume_keyword_hits(text: str, keywords: list[str]) -> list[str]:
    hits: list[str] = []
    for keyword in keywords:
        if len(keyword) < 3:
            continue
        pattern = r"\b" + re.escape(keyword.lower()) + r"\b"
        if re.search(pattern, text):
            hits.append(keyword)
        if len(hits) >= 8:
            break
    return hits
