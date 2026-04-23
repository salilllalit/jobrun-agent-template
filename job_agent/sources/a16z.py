from __future__ import annotations

from datetime import datetime
from typing import Any

from ..models import JobPost
from ..utils.http import HttpError, post_public_json
from .base import JobSource


class A16zSource(JobSource):
    name = "a16z"

    def collect(self, warnings: list[str]) -> list[JobPost]:
        config = self.settings.get("sources", {}).get("a16z", {})
        endpoint = config.get("endpoint", "https://jobs.a16z.com/api-boards/search-jobs")
        max_results = int(config.get("max_results", 300))
        payload = {
            "meta": {"size": max_results},
            "board": {
                "id": config.get("board_id", "andreessen-horowitz"),
                "isParent": bool(config.get("is_parent_board", True)),
            },
            "query": config.get("query", {"jobTypes": ["product-manager"]}),
            "grouped": False,
        }
        try:
            response = post_public_json(endpoint, payload)
        except HttpError as exc:
            warnings.append(f"a16z fetch failed: {exc}")
            return []

        jobs: list[JobPost] = []
        for item in response.get("jobs", []):
            if not isinstance(item, dict):
                continue
            jobs.append(self._to_job(item))
        return jobs

    def _to_job(self, item: dict[str, Any]) -> JobPost:
        locations = unique_strings(item.get("locations") or [])
        job_types = labels(item.get("jobTypes") or [])
        skills = labels(item.get("skills") or [])
        departments = unique_strings(item.get("departments") or [])
        salary = format_salary(item.get("salary"))
        location = ", ".join(locations)
        remote_status = "Remote" if item.get("remote") or "remote" in location.lower() else ""
        if item.get("hybrid") and not remote_status:
            remote_status = "Hybrid"
        description = " ".join(
            part
            for part in [
                " ".join(departments),
                " ".join(job_types),
                " ".join(skills[:12]),
                salary,
            ]
            if part
        )
        apply_url = str(item.get("applyUrl") or item.get("url") or "")
        return JobPost(
            title=str(item.get("title") or ""),
            company=str(item.get("companyName") or item.get("companySlug") or ""),
            location=location,
            remote_status=remote_status,
            apply_url=apply_url,
            source="a16z",
            description=description,
            posted_at=parse_time(item.get("timeStamp")),
            posted_text=str(item.get("timeStamp") or ""),
            source_url=str(item.get("url") or apply_url),
            raw={
                "job_id": item.get("jobId"),
                "company_slug": item.get("companySlug"),
                "departments": departments,
                "job_types": job_types,
            },
        )


def parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def unique_strings(values: list[Any]) -> list[str]:
    seen: set[str] = set()
    clean: list[str] = []
    for value in values:
        text = str(value or "").strip()
        key = text.lower()
        if text and key not in seen:
            seen.add(key)
            clean.append(text)
    return clean


def labels(values: list[Any]) -> list[str]:
    clean: list[str] = []
    for value in values:
        if isinstance(value, dict):
            text = str(value.get("label") or value.get("value") or value.get("id") or "").strip()
        else:
            text = str(value or "").strip()
        if text:
            clean.append(text)
    return unique_strings(clean)


def format_salary(value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    minimum = value.get("minValue")
    maximum = value.get("maxValue")
    currency = value.get("currency") or {}
    currency_label = currency.get("label") if isinstance(currency, dict) else ""
    if minimum and maximum:
        return f"Salary {currency_label} {minimum}-{maximum}"
    if minimum:
        return f"Salary {currency_label} {minimum}+"
    return ""
