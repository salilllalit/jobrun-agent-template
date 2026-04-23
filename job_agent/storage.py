from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import JobPost
from .models import LinkedInPeoplePost


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    temp.replace(path)


class SeenStore:
    def __init__(self, path: Path):
        self.path = path
        self.data = read_json(path, {"jobs": {}, "company_title_keys": {}})

    def filter_new(self, jobs: list[JobPost], run_date_key: str | None = None) -> list[JobPost]:
        seen_jobs = self.data.setdefault("jobs", {})
        seen_company_titles = self.data.setdefault("company_title_keys", {})
        fresh: list[JobPost] = []
        for job in jobs:
            fingerprint = job.fingerprint()
            if fingerprint in seen_jobs and not self._seen_on_run_date(seen_jobs[fingerprint], run_date_key):
                continue
            company_title = job.company_title_key()
            if company_title in seen_company_titles and not self._company_title_seen_on_run_date(
                seen_company_titles[company_title], run_date_key
            ):
                job.notes.append("Possible duplicate: same company and title seen before")
            fresh.append(job)
        return fresh

    def mark_seen(self, jobs: list[JobPost], run_date_key: str | None = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        seen_jobs = self.data.setdefault("jobs", {})
        seen_company_titles = self.data.setdefault("company_title_keys", {})
        for job in jobs:
            existing = seen_jobs.get(job.fingerprint(), {})
            seen_jobs[job.fingerprint()] = {
                **existing,
                "company": job.company,
                "title": job.title,
                "apply_url": job.apply_url,
                "first_seen_at": existing.get("first_seen_at", now),
                "last_seen_at": now,
                "first_seen_run_date": existing.get("first_seen_run_date", run_date_key),
                "last_seen_run_date": run_date_key,
                "source": job.source,
            }
            company_title_key = job.company_title_key()
            existing_title = seen_company_titles.get(company_title_key)
            if isinstance(existing_title, dict):
                existing_title.update({"last_seen_at": now, "last_seen_run_date": run_date_key})
                seen_company_titles[company_title_key] = existing_title
            else:
                seen_company_titles[company_title_key] = {
                    "first_seen_at": existing_title or now,
                    "first_seen_run_date": run_date_key,
                    "last_seen_at": now,
                    "last_seen_run_date": run_date_key,
                }
        write_json(self.path, self.data)

    def was_seen_today(self, job: JobPost, run_date_key: str | None) -> bool:
        seen_jobs = self.data.setdefault("jobs", {})
        record = seen_jobs.get(job.fingerprint())
        return bool(record and self._seen_on_run_date(record, run_date_key))

    def _seen_on_run_date(self, record: dict, run_date_key: str | None) -> bool:
        if not run_date_key:
            return False
        return record.get("first_seen_run_date") == run_date_key or record.get("last_seen_run_date") == run_date_key or str(
            record.get("first_seen_at", "")
        ).startswith(run_date_key)

    def _company_title_seen_on_run_date(self, record: dict | str, run_date_key: str | None) -> bool:
        if not run_date_key:
            return False
        if isinstance(record, dict):
            return (
                record.get("first_seen_run_date") == run_date_key
                or record.get("last_seen_run_date") == run_date_key
                or str(record.get("first_seen_at", "")).startswith(run_date_key)
            )
        return str(record).startswith(run_date_key)


def write_run_log(root: Path, payload: dict[str, Any]) -> Path:
    logs_dir = root / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    path = logs_dir / f"run-{stamp}.json"
    write_json(path, payload)
    return path


class LinkedInPeoplePostStore:
    def __init__(self, path: Path):
        self.path = path
        self.data = read_json(path, {"posts": {}})

    def was_seen_today(self, post: LinkedInPeoplePost, run_date_key: str | None) -> bool:
        record = self.data.setdefault("posts", {}).get(post.fingerprint())
        if not record or not run_date_key:
            return False
        return record.get("first_seen_run_date") == run_date_key or record.get("last_seen_run_date") == run_date_key

    def mark_seen(self, posts: list[LinkedInPeoplePost], run_date_key: str | None = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        records = self.data.setdefault("posts", {})
        for post in posts:
            existing = records.get(post.fingerprint(), {})
            records[post.fingerprint()] = {
                **existing,
                "title": post.title,
                "post_url": post.post_url,
                "poster_name": post.poster_name,
                "inferred_role": post.inferred_role,
                "inferred_company": post.inferred_company,
                "first_seen_at": existing.get("first_seen_at", now),
                "last_seen_at": now,
                "first_seen_run_date": existing.get("first_seen_run_date", run_date_key),
                "last_seen_run_date": run_date_key,
            }
        write_json(self.path, self.data)
