from __future__ import annotations

from datetime import datetime

from ..models import JobPost
from ..utils.html_tools import strip_html
from ..utils.http import HttpError, fetch_json
from .base import JobSource


class GreenhouseSource(JobSource):
    name = "greenhouse"

    def collect(self, warnings: list[str]) -> list[JobPost]:
        boards = self.settings.get("sources", {}).get("greenhouse_boards", [])
        jobs: list[JobPost] = []
        for board in boards:
            url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
            try:
                payload = fetch_json(url)
            except HttpError:
                continue
            for item in payload.get("jobs", []):
                location = item.get("location") or {}
                departments = item.get("departments") or []
                department_text = ", ".join(str(dep.get("name", "")) for dep in departments if isinstance(dep, dict))
                updated = parse_greenhouse_time(item.get("updated_at"))
                job = JobPost(
                    title=str(item.get("title") or ""),
                    company=board_to_label(board),
                    location=str(location.get("name") or ""),
                    remote_status="Remote" if "remote" in str(location.get("name") or "").lower() else "",
                    apply_url=str(item.get("absolute_url") or ""),
                    source="Greenhouse",
                    description=strip_html(str(item.get("content") or "")),
                    posted_at=updated,
                    posted_text=str(item.get("updated_at") or ""),
                    source_url=str(item.get("absolute_url") or ""),
                    raw={"greenhouse_id": item.get("id"), "department": department_text},
                )
                if updated:
                    job.notes.append("Freshness based on Greenhouse updated_at")
                jobs.append(job)
        return jobs


def parse_greenhouse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def board_to_label(board: str) -> str:
    exceptions = {
        "doordashusa": "DoorDash",
    }
    if board in exceptions:
        return exceptions[board]
    return " ".join(part.capitalize() for part in board.replace("-", " ").split())

