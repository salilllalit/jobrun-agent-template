from __future__ import annotations

import unittest

from job_agent.gmail import EmailSafetyError, GmailClient


class GmailSafetyTests(unittest.TestCase):
    def test_rejects_external_send_recipient(self) -> None:
        client = GmailClient("token", allowed_send_recipients=["owner@example.com"])
        with self.assertRaises(EmailSafetyError):
            client._validate_send_recipients("recruiter@example.com")

    def test_allows_configured_notification_recipient(self) -> None:
        client = GmailClient("token", allowed_send_recipients=["owner@example.com"])
        client._validate_send_recipients("owner@example.com")


if __name__ == "__main__":
    unittest.main()
