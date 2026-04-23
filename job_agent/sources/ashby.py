from __future__ import annotations

from datetime import datetime
from typing import Any

from ..models import JobPost
from ..utils.http import HttpError, fetch_json
from .base import JobSource


class AshbySource(JobSource):
    name = "ashby"

    def collect(self, warnings: list[str]) -> list[JobPost]:
        boards = self.settings.get("sources", {}).get("ashby_boards", [])
        jobs: list[JobPost] = []
        for board in boards:
            url = f"https://api.ashbyhq.com/posting-api/job-board/{board}"
            try:
                payload = fetch_json(url, headers={"Accept": "application/json"})
            except HttpError:
                continue
            board_jobs = payload.get("jobs", []) if isinstance(payload, dict) else []
            for item in board_jobs:
                if isinstance(item, dict):
                    jobs.append(self._to_job(board, item))
        return jobs

    def _to_job(self, board: str, item: dict[str, Any]) -> JobPost:
        location = build_location(item)
        workplace = str(item.get("workplaceType") or "")
        remote_status = workplace
        if item.get("isRemote") and "remote" not in remote_status.lower():
            remote_status = "Remote" if not remote_status else f"{remote_status}, Remote"
        return JobPost(
            title=str(item.get("title") or ""),
            company=board_to_label(board),
            location=location,
            remote_status=remote_status,
            apply_url=str(item.get("applyUrl") or item.get("jobUrl") or ""),
            source="Ashby",
            description=str(item.get("descriptionPlain") or ""),
            posted_at=parse_time(item.get("publishedAt")),
            posted_text=str(item.get("publishedAt") or ""),
            source_url=str(item.get("jobUrl") or item.get("applyUrl") or ""),
            raw={
                "ashby_id": item.get("id"),
                "department": item.get("department"),
                "team": item.get("team"),
                "employment_type": item.get("employmentType"),
            },
        )


def build_location(item: dict[str, Any]) -> str:
    values: list[str] = []
    primary = str(item.get("location") or "").strip()
    if primary:
        values.append(primary)
    for secondary in item.get("secondaryLocations") or []:
        if isinstance(secondary, dict):
            text = str(secondary.get("location") or secondary.get("name") or "").strip()
        else:
            text = str(secondary or "").strip()
        if text:
            values.append(text)
    return ", ".join(unique(values))


def unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    clean: list[str] = []
    for value in values:
        key = value.lower()
        if key not in seen:
            seen.add(key)
            clean.append(value)
    return clean


def parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def board_to_label(board: str) -> str:
    exceptions = {
        "OpenAI": "OpenAI",
        "ScaleAI": "Scale AI",
    }
    if board in exceptions:
        return exceptions[board]
    return " ".join(part.capitalize() for part in board.replace("-", " ").split())
