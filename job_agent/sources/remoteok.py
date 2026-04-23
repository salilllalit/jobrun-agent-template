from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ..models import JobPost
from ..utils.http import HttpError, fetch_json
from .base import JobSource


class RemoteOKSource(JobSource):
    name = "remoteok"
    api_url = "https://remoteok.com/api"

    def collect(self, warnings: list[str]) -> list[JobPost]:
        try:
            payload = fetch_json(self.api_url, headers={"Accept": "application/json"})
        except HttpError as exc:
            warnings.append(f"RemoteOK fetch failed: {exc}")
            return []
        if not isinstance(payload, list):
            warnings.append("RemoteOK returned an unexpected response.")
            return []

        jobs: list[JobPost] = []
        for item in payload:
            if not isinstance(item, dict) or "position" not in item:
                continue
            tags = item.get("tags") or []
            description = " ".join(str(part) for part in [item.get("description", ""), " ".join(tags)])
            jobs.append(
                JobPost(
                    title=str(item.get("position") or ""),
                    company=str(item.get("company") or ""),
                    location=str(item.get("location") or "Remote"),
                    remote_status="Remote",
                    apply_url=str(item.get("url") or item.get("apply_url") or ""),
                    source="RemoteOK",
                    description=description,
                    posted_at=parse_remoteok_date(item),
                    posted_text=str(item.get("date") or ""),
                    source_url=str(item.get("url") or ""),
                    raw={"tags": tags},
                )
            )
        return jobs


def parse_remoteok_date(item: dict[str, Any]) -> datetime | None:
    epoch = item.get("epoch")
    if isinstance(epoch, int | float):
        return datetime.fromtimestamp(epoch, timezone.utc)
    value = item.get("date")
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None

