from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from job_agent.filters import filter_jobs, mark_freshness_bucket, visa_allowed
from job_agent.models import JobPost


class FilterTests(unittest.TestCase):
    def settings(self) -> dict:
        return {
            "search": {
                "freshness_hours": 24,
                "allow_uncertain_freshness": False,
                "include_locations": ["remote", "washington", "california", "united states"],
                "exclude_companies": ["Amazon"],
            }
        }

    def test_excludes_no_sponsorship(self) -> None:
        job = JobPost(
            title="Senior Product Manager",
            company="Example",
            location="Remote, United States",
            apply_url="https://example.com",
            source="test",
            description="Candidates must be authorized to work without sponsorship.",
            posted_at=datetime.now(timezone.utc),
        )
        self.assertFalse(visa_allowed(job))

    def test_keeps_remote_pm(self) -> None:
        job = JobPost(
            title="Product Manager",
            company="Example",
            location="Remote, United States",
            apply_url="https://example.com",
            source="test",
            posted_at=datetime.now(timezone.utc),
        )
        kept, warnings = filter_jobs([job], self.settings(), now=datetime.now(timezone.utc))
        self.assertEqual(len(kept), 1)
        self.assertEqual(warnings, [])

    def test_excludes_amazon(self) -> None:
        job = JobPost(
            title="Product Manager",
            company="Amazon Web Services",
            location="Remote, United States",
            apply_url="https://example.com",
            source="test",
            posted_at=datetime.now(timezone.utc),
        )
        kept, _ = filter_jobs([job], self.settings(), now=datetime.now(timezone.utc))
        self.assertEqual(kept, [])

    def test_backfill_marks_older_job(self) -> None:
        now = datetime.now(timezone.utc)
        job = JobPost(
            title="Product Manager",
            company="Example",
            location="Remote, United States",
            apply_url="https://example.com",
            source="test",
            posted_at=now - timedelta(days=10),
        )
        kept, _ = filter_jobs(
            [job],
            self.settings(),
            now=now,
            freshness_hours_override=24 * 90,
        )
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].raw["freshness_bucket"], "backfill")
        self.assertIn("Backfill: older than 24h", kept[0].notes)

    def test_mark_freshness_bucket_keeps_recent_job_fresh(self) -> None:
        now = datetime.now(timezone.utc)
        job = JobPost(
            title="Product Manager",
            company="Example",
            location="Remote, United States",
            apply_url="https://example.com",
            source="test",
            posted_at=now - timedelta(hours=2),
        )
        mark_freshness_bucket(job, 24, now)
        self.assertEqual(job.raw["freshness_bucket"], "fresh")


if __name__ == "__main__":
    unittest.main()
