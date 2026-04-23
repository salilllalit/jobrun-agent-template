from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ..models import JobPost
from ..utils.http import HttpError, fetch_json
from .base import JobSource


class LeverSource(JobSource):
    name = "lever"

    def collect(self, warnings: list[str]) -> list[JobPost]:
        companies = self.settings.get("sources", {}).get("lever_companies", [])
        jobs: list[JobPost] = []
        for company in companies:
            url = f"https://api.lever.co/v0/postings/{company}?mode=json"
            try:
                payload = fetch_json(url)
            except HttpError:
                continue
            if not isinstance(payload, list):
                continue
            for item in payload:
                if not isinstance(item, dict):
                    continue
                categories = item.get("categories") or {}
                if not isinstance(categories, dict):
                    categories = {}
                lists = item.get("lists") or []
                if not isinstance(lists, list):
                    lists = []
                list_text = lever_list_text(lists)
                description = " ".join(
                    str(part)
                    for part in [
                        item.get("descriptionPlain", ""),
                        item.get("additionalPlain", ""),
                        list_text,
                    ]
                    if part
                )
                created_at = item.get("createdAt")
                jobs.append(
                    JobPost(
                        title=str(item.get("text") or ""),
                        company=company_to_label(company),
                        location=str(categories.get("location") or ""),
                        remote_status=str(categories.get("commitment") or ""),
                        apply_url=str(item.get("hostedUrl") or item.get("applyUrl") or ""),
                        source="Lever",
                        description=description,
                        posted_at=parse_lever_timestamp(created_at),
                        posted_text="",
                        source_url=str(item.get("hostedUrl") or ""),
                        raw={"lever_id": item.get("id"), "team": categories.get("team")},
                    )
                )
        return jobs


def parse_lever_timestamp(value: Any) -> datetime | None:
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value / 1000, timezone.utc)
    return None


def lever_list_text(lists: list[Any]) -> str:
    sections: list[str] = []
    for section in lists:
        if not isinstance(section, dict):
            sections.append(str(section))
            continue
        content_items = section.get("content", [])
        if not isinstance(content_items, list):
            content_items = [content_items]
        for content in content_items:
            if isinstance(content, dict):
                sections.append(str(content.get("text", "")))
            else:
                sections.append(str(content))
    return " ".join(part for part in sections if part)


def company_to_label(slug: str) -> str:
    exceptions = {
        "doordashusa": "DoorDash",
        "remotecom": "Remote",
    }
    if slug in exceptions:
        return exceptions[slug]
    return " ".join(part.capitalize() for part in slug.replace("-", " ").split())
