from __future__ import annotations

import unittest
from pathlib import Path
import shutil
import uuid

from job_agent.models import JobPost
from job_agent.storage import SeenStore


class SeenStoreTests(unittest.TestCase):
    def test_filters_exact_duplicate_after_mark_seen(self) -> None:
        tmp = Path.cwd() / "data" / f"test-{uuid.uuid4().hex}"
        tmp.mkdir(parents=True)
        try:
            path = tmp / "seen.json"
            store = SeenStore(path)
            job = JobPost(
                title="Product Manager",
                company="Example",
                location="Remote",
                apply_url="https://example.com/jobs/1?utm=test",
                source="test",
            )
            self.assertEqual(len(store.filter_new([job], run_date_key="2099-04-20")), 1)
            store.mark_seen([job], run_date_key="2099-04-20")
            again = SeenStore(path)
            self.assertEqual(len(again.filter_new([job], run_date_key="2099-04-20")), 1)
            self.assertEqual(again.filter_new([job], run_date_key="2099-04-21"), [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
