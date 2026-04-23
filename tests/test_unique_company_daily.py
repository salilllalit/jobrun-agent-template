from __future__ import annotations

import shutil
import unittest
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from job_agent.main import company_title_seen_recently, recent_run_dates, select_unique_company_jobs
from job_agent.models import JobPost
from job_agent.storage import SeenStore


class UniqueCompanyDailyTests(unittest.TestCase):
    def test_recent_run_dates_includes_current_and_previous_day(self) -> None:
        run_date = datetime(2026, 4, 22, 3, 0, tzinfo=ZoneInfo("America/Los_Angeles"))
        self.assertEqual(recent_run_dates(run_date, 2), {"2026-04-22", "2026-04-21"})

    def test_company_title_seen_recently_checks_run_dates(self) -> None:
        record = {
            "first_seen_run_date": "2026-04-20",
            "last_seen_run_date": "2026-04-21",
        }
        self.assertTrue(company_title_seen_recently(record, {"2026-04-21", "2026-04-22"}))
        self.assertFalse(company_title_seen_recently(record, {"2026-04-22"}))

    def test_select_unique_company_jobs_excludes_recent_and_repeated_companies(self) -> None:
        tmp = Path.cwd() / "data" / f"test-{uuid.uuid4().hex}"
        tmp.mkdir(parents=True)
        try:
            store = SeenStore(tmp / "seen.json")
            recent_job = JobPost(
                title="Senior Product Manager, Recent",
                company="Lyft",
                location="San Francisco, CA",
                apply_url="https://example.com/recent",
                source="test",
            )
            store.mark_seen([recent_job], run_date_key="2026-04-22")

            jobs = [
                recent_job,
                JobPost(
                    title="Senior Product Manager, Another Lyft",
                    company="Lyft",
                    location="San Francisco, CA",
                    apply_url="https://example.com/lyft2",
                    source="test",
                ),
                JobPost(
                    title="Senior Product Manager, Platform",
                    company="FloQast",
                    location="Los Angeles, CA",
                    apply_url="https://example.com/floqast",
                    source="test",
                ),
                JobPost(
                    title="Product Manager, Audience Platforms",
                    company="Definitive Healthcare",
                    location="United States",
                    apply_url="https://example.com/definitive",
                    source="test",
                ),
            ]
            selected_jobs = [
                JobPost(
                    title="Top Job",
                    company="Klaviyo",
                    location="San Francisco, CA",
                    apply_url="https://example.com/klaviyo",
                    source="test",
                )
            ]
            config = {
                "output": {
                    "daily_unique_company_tab_enabled": True,
                    "daily_unique_company_count": 10,
                    "daily_unique_company_lookback_days": 2,
                }
            }
            result = select_unique_company_jobs(
                jobs,
                store,
                datetime(2026, 4, 22, 3, 0, tzinfo=ZoneInfo("America/Los_Angeles")),
                selected_jobs,
                config,
            )
            self.assertEqual(
                [(job.company, job.title) for job in result],
                [
                    ("Lyft", "Senior Product Manager, Another Lyft"),
                    ("FloQast", "Senior Product Manager, Platform"),
                    ("Definitive Healthcare", "Product Manager, Audience Platforms"),
                ],
            )
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
