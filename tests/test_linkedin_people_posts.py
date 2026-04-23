from __future__ import annotations

import unittest
from pathlib import Path

from job_agent.linkedin_people_posts import enrich_post, is_relevant_people_post, load_manual_people_posts
from job_agent.models import JobPost, LinkedInPeoplePost, ResumeProfile


class LinkedInPeoplePostTests(unittest.TestCase):
    def test_load_manual_linkedin_post_result(self) -> None:
        path = Path.cwd() / "data" / "test-linkedin-posts.csv"
        path.write_text(
            "title,post_url,snippet,poster_name,posted_at,apply_url,email\n"
            "\"Jane Doe on LinkedIn: I'm hiring a Senior Product Manager\","
            "https://www.linkedin.com/posts/jane-doe_hiring-product-manager-activity-123,"
            "\"I'm hiring a Senior Product Manager for our marketplace team.\","
            "Jane Doe,2 hours ago,,\n",
            encoding="utf-8",
        )
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        posts = load_manual_people_posts(path, [])
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0].poster_name, "Jane Doe")
        self.assertTrue(is_relevant_people_post(posts[0]))

    def test_enrich_post_finds_similar_job(self) -> None:
        post = LinkedInPeoplePost(
            title="Jane Doe on LinkedIn: I'm hiring a Senior Product Manager at Lyft",
            post_url="https://www.linkedin.com/posts/jane-doe_hiring-product-manager-activity-123",
            snippet="I'm hiring a Senior Product Manager at Lyft for marketplace verticals.",
            source_query="query",
        )
        jobs = [
            JobPost(
                title="Group Product Manager, Verticals",
                company="Lyft",
                location="San Francisco, CA",
                apply_url="https://example.com/lyft",
                source="test",
            )
        ]
        profile = ResumeProfile(path="resume", text="", keywords=["marketplace", "ecommerce"])
        settings = {
            "search": {
                "tier_1_terms": ["marketplace", "ecommerce", "consumer"],
                "tier_2_terms": ["platform", "ai", "ml"],
            },
            "linkedin": {"connection_note_max_chars": 280},
        }
        enrich_post(post, profile, jobs, settings)
        self.assertIn("Lyft", post.similar_job)
        self.assertGreaterEqual(post.score, 60)


if __name__ == "__main__":
    unittest.main()
