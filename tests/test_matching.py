from __future__ import annotations

import unittest
from datetime import datetime, timezone

from job_agent.matching import score_job
from job_agent.models import JobPost, ResumeProfile


class MatchingTests(unittest.TestCase):
    def test_tier_one_terms_raise_score(self) -> None:
        job = JobPost(
            title="Senior Product Manager, Marketplace",
            company="Example",
            location="Remote, United States",
            apply_url="https://example.com",
            source="test",
            description="Build ecommerce marketplace products for buyers and sellers.",
            posted_at=datetime.now(timezone.utc),
            visa_note="Not stated",
        )
        profile = ResumeProfile(path="resume.pdf", text="", keywords=["marketplace", "ecommerce", "growth"])
        settings = {
            "search": {
                "tier_1_terms": ["marketplace", "ecommerce", "consumer", "buyer", "seller"],
                "tier_2_terms": ["ai", "ml", "platform"],
            }
        }
        score, reasons = score_job(job, profile, settings)
        self.assertGreaterEqual(score, 70)
        self.assertTrue(any("Tier 1" in reason for reason in reasons))


if __name__ == "__main__":
    unittest.main()

