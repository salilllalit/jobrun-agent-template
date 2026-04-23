from __future__ import annotations

import re
import urllib.parse
from datetime import datetime, timedelta, timezone

from ..models import JobPost
from ..utils.html_tools import clean_url, first_group, first_text, strip_html
from ..utils.http import HttpError, fetch_text
from .base import JobSource


CARD_RE = re.compile(r'<div id="job-card-(\d+)".*?(?=<div id="job-card-\d+"|\Z)', re.IGNORECASE | re.DOTALL)


class BuiltInSource(JobSource):
    name = "builtin"

    def collect(self, warnings: list[str]) -> list[JobPost]:
        source_config = self.settings.get("sources", {})
        urls = source_config.get("builtin_urls", ["https://builtin.com/jobs/remote/product"])
        max_results = int(source_config.get("builtin_max_results", 75))
        jobs: list[JobPost] = []
        for entry in urls:
            url = entry.get("url") if isinstance(entry, dict) else str(entry)
            if not url:
                continue
            try:
                response = fetch_text(url)
            except HttpError as exc:
                warnings.append(f"Built In fetch failed for {url}: {exc}")
                continue
            jobs.extend(parse_cards(response.text, response.url))
            if len(jobs) >= max_results:
                break
        return jobs[:max_results]


def parse_cards(html: str, base_url: str) -> list[JobPost]:
    now = datetime.now(timezone.utc)
    jobs: list[JobPost] = []
    for match in CARD_RE.finditer(html):
        card = match.group(0)
        title = first_text(r'data-id="job-card-title"[^>]*>(.*?)</a>', card)
        if not title:
            continue
        company = first_text(r'data-id="company-title"[^>]*>\s*<span>(.*?)</span>', card)
        relative_url = clean_url(
            first_group(r'data-id="job-card-title"[^>]*(?:data-alias|href)="([^"]+)"', card)
        )
        apply_url = urllib.parse.urljoin(base_url, relative_url)
        posted_text = first_text(
            r'<span[^>]*>\s*(?:<i[^>]*></i>)?\s*((?:Re)?Posted\s+[^<]+?Ago|(?:Re)?Posted\s+Yesterday|New)\s*</span>',
            card,
        )
        location = extract_attribute_after_icon("fa-location-dot", card)
        remote_status = extract_attribute_after_icon("fa-house-building", card)
        description = first_text(r'<div class="fs-sm fw-regular mb-md text-gray-04">(.*?)</div>', card)
        skills = " ".join(re.findall(r'<span class="fs-xs text-gray-04 mx-sm">(.*?)</span>', card, re.DOTALL))
        description = strip_html(" ".join([description, skills]))
        jobs.append(
            JobPost(
                title=title,
                company=company,
                location=location,
                remote_status=remote_status,
                apply_url=apply_url,
                source="Built In",
                description=description,
                posted_at=parse_relative_posted_at(posted_text, now),
                posted_text=posted_text,
                source_url=apply_url,
                raw={"builtin_id": match.group(1)},
            )
        )
    return jobs


def extract_attribute_after_icon(icon_class: str, card: str) -> str:
    pattern = rf'{re.escape(icon_class)}[^<]*</i>.*?<span class="font-barlow text-gray-04">(.*?)</span>'
    return first_text(pattern, card)


def parse_relative_posted_at(value: str, now: datetime | None = None) -> datetime | None:
    now = now or datetime.now(timezone.utc)
    text = (value or "").strip().lower()
    if not text:
        return None
    if text == "new" or "today" in text:
        return now
    if "yesterday" in text:
        return now - timedelta(days=1)
    hour_match = re.search(r"(\d+)\s+hours?\s+ago", text)
    if hour_match:
        return now - timedelta(hours=int(hour_match.group(1)))
    day_match = re.search(r"(\d+)\s+days?\s+ago", text)
    if day_match:
        return now - timedelta(days=int(day_match.group(1)))
    return None
