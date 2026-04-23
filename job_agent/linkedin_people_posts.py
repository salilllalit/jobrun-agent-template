from __future__ import annotations

import csv
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .email_detection import ACTION_RE, EMAIL_RE
from .models import JobPost, LinkedInPeoplePost, ResumeProfile, normalize_text, slugify_key


POST_HEADERS = [
    "Rank",
    "Score",
    "Inferred role",
    "Inferred company",
    "Posted by",
    "Poster type",
    "Freshness",
    "LinkedIn post link",
    "Apply link found",
    "Email found",
    "Gmail draft created",
    "Why it matches",
    "Similar to top-50 job",
    "LinkedIn connection note",
    "Notes",
]

HIRING_RE = re.compile(
    r"\b("
    r"i'?m hiring|we'?re hiring|we are hiring|hiring|join my team|join our team|"
    r"looking for|open role|open roles|new role|my team is growing|recruiting"
    r")\b",
    re.IGNORECASE,
)

PRODUCT_ROLE_RE = re.compile(
    r"\b("
    r"senior product manager|sr\.?\s+product manager|product manager|"
    r"group product manager|principal product manager|lead product manager|"
    r"technical product manager|platform product manager|growth product manager|"
    r"ai product manager|data product manager|e-?commerce product manager|"
    r"marketplace product manager|consumer product manager|pm\b"
    r")\b",
    re.IGNORECASE,
)

NON_PEOPLE_POST_RE = re.compile(r"\b(company page|jobs on linkedin|linkedin jobs)\b", re.IGNORECASE)
ROLE_EXCLUDE_RE = re.compile(
    r"\b(product marketing manager|product designer|hardware product manager)\b",
    re.IGNORECASE,
)

APPLY_URL_RE = re.compile(
    r"https?://[^\s\"'<>]+",
    re.IGNORECASE,
)

POST_URL_RE = re.compile(
    r"^https?://([a-z]+\.)?linkedin\.com/(posts|feed/update|pulse)",
    re.IGNORECASE,
)

POSTER_TYPE_TERMS = [
    ("Recruiter", ["recruiter", "talent acquisition", "sourcer"]),
    ("Hiring manager", ["hiring manager", "manager", "director", "head of", "vp ", "vice president"]),
    ("PM / Product leader", ["product manager", "product lead", "head of product", "product director", "chief product"]),
    ("Founder / executive", ["founder", "co-founder", "ceo", "cto", "coo"]),
]


def collect_linkedin_people_posts(
    settings: dict,
    profile: ResumeProfile,
    jobs: list[JobPost],
    warnings: list[str],
) -> list[LinkedInPeoplePost]:
    config = settings.get("linkedin_people_posts", {})
    if not config.get("enabled", True):
        return []

    seen: set[str] = set()
    posts: list[LinkedInPeoplePost] = []
    root = Path(settings.get("_root", Path.cwd()))
    manual_path = Path(config.get("manual_posts_path", "data/linkedin_people_posts_manual.csv"))
    if not manual_path.is_absolute():
        manual_path = root / manual_path

    for post in load_manual_people_posts(manual_path, warnings):
        fingerprint = post.fingerprint()
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        if not is_recent_manual_post(post, int(config.get("freshness_hours", 24))):
            continue
        if not is_relevant_people_post(post):
            continue
        enrich_post(post, profile, jobs, settings)
        posts.append(post)

    ranked = sorted(posts, key=lambda item: item.score, reverse=True)
    return ranked[: int(config.get("max_posts", 20))]


def load_manual_people_posts(path: Path, warnings: list[str]) -> list[LinkedInPeoplePost]:
    if not path.exists():
        return []
    posts: list[LinkedInPeoplePost] = []
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                post_url = (row.get("post_url") or row.get("linkedin_post_link") or "").strip()
                if not POST_URL_RE.search(post_url):
                    continue
                posts.append(
                    LinkedInPeoplePost(
                        title=(row.get("title") or row.get("role") or "LinkedIn people post").strip(),
                        post_url=post_url,
                        snippet=(row.get("snippet") or row.get("post_text") or "").strip(),
                        source_query="manual import",
                        posted_text=(row.get("posted_at") or row.get("posted_text") or "").strip(),
                        poster_name=(row.get("poster_name") or "").strip(),
                        apply_url=(row.get("apply_url") or "").strip(),
                        email_contact=(row.get("email") or "").strip(),
                    )
                )
    except Exception as exc:
        warnings.append(f"Manual LinkedIn people-post file could not be read: {exc}")
    return posts


def is_recent_manual_post(post: LinkedInPeoplePost, freshness_hours: int) -> bool:
    if not post.posted_text:
        return False
    text = post.posted_text.strip().lower()
    if text in {"today", "just now"}:
        return True
    relative = re.search(r"(\d+)\s*(m|min|minute|minutes|h|hr|hour|hours)\b", text)
    if relative:
        amount = int(relative.group(1))
        unit = relative.group(2)
        hours = amount / 60 if unit.startswith(("m", "min")) else amount
        return hours <= freshness_hours
    try:
        parsed = datetime.fromisoformat(post.posted_text.replace("Z", "+00:00"))
    except ValueError:
        return False
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed >= datetime.now(timezone.utc) - timedelta(hours=freshness_hours)


def is_relevant_people_post(post: LinkedInPeoplePost) -> bool:
    text = post.combined_text
    if NON_PEOPLE_POST_RE.search(text):
        return False
    if ROLE_EXCLUDE_RE.search(text):
        return False
    if not PRODUCT_ROLE_RE.search(text):
        return False
    if not HIRING_RE.search(text):
        return False
    return True


def enrich_post(
    post: LinkedInPeoplePost,
    profile: ResumeProfile,
    jobs: list[JobPost],
    settings: dict,
) -> None:
    post.poster_name = infer_poster_name(post.title)
    post.poster_type = infer_poster_type(post.combined_text)
    post.inferred_role = infer_role(post.combined_text)
    post.inferred_company = infer_company(post.combined_text, jobs)
    post.apply_url = infer_apply_url(post.combined_text)
    post.email_contact = infer_email(post.combined_text)
    post.similar_job = find_similar_job(post, jobs)
    post.score, post.match_reasons = score_post(post, profile, settings)
    post.connection_note = connection_note_for_post(post, int(settings.get("linkedin", {}).get("connection_note_max_chars", 280)))


def infer_poster_name(title: str) -> str:
    cleaned = title
    cleaned = re.sub(r"\s*\|\s*LinkedIn.*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+on LinkedIn:.*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+on LinkedIn$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.split(r"\s+•\s+", cleaned, maxsplit=1)[0]
    if len(cleaned) <= 80:
        return cleaned.strip()
    return ""


def infer_poster_type(text: str) -> str:
    lowered = text.lower()
    for label, terms in POSTER_TYPE_TERMS:
        if any(term in lowered for term in terms):
            return label
    return "Person post"


def infer_role(text: str) -> str:
    match = PRODUCT_ROLE_RE.search(text)
    if not match:
        return "Product Manager"
    value = match.group(1)
    if value.lower() == "pm":
        return "Product Manager"
    return normalize_text(value).title().replace("Ai ", "AI ").replace("Pm", "PM")


def infer_company(text: str, jobs: list[JobPost]) -> str:
    lowered = text.lower()
    for job in jobs:
        company = job.company.strip()
        if company and company.lower() in lowered:
            return company
    patterns = [
        r"\bat\s+([A-Z][A-Za-z0-9&.\- ]{2,40})\b",
        r"\bjoin\s+([A-Z][A-Za-z0-9&.\- ]{2,40})\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            company = normalize_text(match.group(1))
            company = re.sub(r"\s+(as|for|to|and|in|on)\b.*$", "", company, flags=re.IGNORECASE)
            if len(company) <= 40:
                return company
    return ""


def infer_apply_url(text: str) -> str:
    for match in APPLY_URL_RE.finditer(text):
        url = match.group(0).rstrip(").,")
        if "linkedin.com" in url.lower():
            continue
        return url
    return ""


def infer_email(text: str) -> str:
    match = EMAIL_RE.search(text)
    if not match:
        return ""
    start = max(0, match.start() - 160)
    end = min(len(text), match.end() + 160)
    context = text[start:end]
    if not ACTION_RE.search(context):
        return ""
    return match.group(0)


def find_similar_job(post: LinkedInPeoplePost, jobs: list[JobPost]) -> str:
    post_key = slugify_key(post.combined_text)
    best_job: JobPost | None = None
    best_score = 0

    for job in jobs:
        score = 0
        company_key = slugify_key(job.company)
        title_key = slugify_key(job.title)
        if company_key and company_key in post_key:
            score += 6
        if title_key and title_key in post_key:
            score += 5
        post_words = set(post_key.split())
        job_words = set((company_key + " " + title_key).split())
        overlap = post_words & job_words
        score += min(5, len(overlap))
        if score > best_score:
            best_score = score
            best_job = job

    if best_job and best_score >= 6:
        return f"{best_job.company} - {best_job.title} ({best_job.apply_url})"
    return "No clear match in top 50"


def score_post(post: LinkedInPeoplePost, profile: ResumeProfile, settings: dict) -> tuple[int, list[str]]:
    text = post.combined_text.lower()
    score = 0
    reasons: list[str] = []

    if PRODUCT_ROLE_RE.search(text):
        score += 28
        reasons.append("Product role mentioned")
    if HIRING_RE.search(text):
        score += 24
        reasons.append("Human hiring signal")
    if post.poster_type in {"Recruiter", "Hiring manager", "PM / Product leader", "Founder / executive"}:
        score += 8
        reasons.append(f"Posted by {post.poster_type.lower()}")

    tier_1_hits = [term for term in settings["search"].get("tier_1_terms", []) if term.lower() in text]
    if tier_1_hits:
        score += min(16, 6 + 3 * len(set(tier_1_hits)))
        reasons.append(f"Tier 1 domain: {', '.join(sorted(set(tier_1_hits))[:4])}")

    tier_2_hits = [term for term in settings["search"].get("tier_2_terms", []) if term.lower() in text]
    if tier_2_hits:
        score += min(10, 4 + 2 * len(set(tier_2_hits)))
        reasons.append(f"Tier 2 domain: {', '.join(sorted(set(tier_2_hits))[:4])}")

    keyword_hits = [keyword for keyword in profile.keywords[:40] if re.search(r"\b" + re.escape(keyword.lower()) + r"\b", text)]
    if keyword_hits:
        score += min(12, 2 * len(keyword_hits))
        reasons.append(f"Resume keyword overlap: {', '.join(keyword_hits[:5])}")

    if post.apply_url:
        score += 4
        reasons.append("Apply link found in post snippet")
    if post.email_contact:
        score += 3
        reasons.append("Email contact found in post snippet")
    if post.similar_job != "No clear match in top 50":
        score += 4
        reasons.append("Similar to a top-50 job listing")

    return min(score, 100), reasons


def connection_note_for_post(post: LinkedInPeoplePost, max_chars: int) -> str:
    role = post.inferred_role or "Product Manager role"
    company = f" at {post.inferred_company}" if post.inferred_company else ""
    note = (
        f"Hi {post.poster_name.split()[0] if post.poster_name else ''}, "
        f"I saw your post about the {role}{company}. "
        f"My PM background spans marketplace, ecommerce, and consumer products. "
        f"I'd love to connect."
    )
    note = normalize_text(note)
    if len(note) <= max_chars:
        return note
    return note[: max_chars - 3].rstrip() + "..."
