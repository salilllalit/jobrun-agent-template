from __future__ import annotations

import base64
from email.message import EmailMessage
from email.utils import getaddresses

from .models import JobPost, LinkedInPeoplePost
from .utils.http import post_json


class EmailSafetyError(RuntimeError):
    pass


class GmailClient:
    def __init__(self, access_token: str, allowed_send_recipients: list[str] | None = None):
        self.access_token = access_token
        self.allowed_send_recipients = {recipient.lower() for recipient in (allowed_send_recipients or [])}

    def create_draft(self, to: str, subject: str, body: str) -> str:
        raw = _message_raw(to=to, subject=subject, body=body)
        payload = {"message": {"raw": raw}}
        response = post_json(
            "https://gmail.googleapis.com/gmail/v1/users/me/drafts",
            self.access_token,
            payload,
        )
        return response.get("id", "")

    def send_email(self, to: str, subject: str, body: str) -> str:
        self._validate_send_recipients(to)
        raw = _message_raw(to=to, subject=subject, body=body)
        response = post_json(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
            self.access_token,
            {"raw": raw},
        )
        return response.get("id", "")

    def _validate_send_recipients(self, to: str) -> None:
        addresses = {address.lower() for _, address in getaddresses([to]) if address}
        if not addresses:
            raise EmailSafetyError("Refusing to send email without a recipient.")
        if not self.allowed_send_recipients:
            raise EmailSafetyError("Refusing to send email because no allowed recipients are configured.")
        blocked = addresses - self.allowed_send_recipients
        if blocked:
            raise EmailSafetyError(
                "Refusing to send email to non-approved recipient(s): "
                + ", ".join(sorted(blocked))
            )


def _message_raw(to: str, subject: str, body: str) -> str:
    message = EmailMessage()
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    return base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")


def build_job_draft(job: JobPost) -> tuple[str, str, str]:
    subject = f"Interest in {job.title} at {job.company}"
    body = (
        f"Hi,\n\n"
        f"I saw the {job.title} role at {job.company} and wanted to reach out as requested in the posting.\n\n"
        f"My product background aligns with this role through: {', '.join(job.match_reasons[:3]) or 'relevant PM experience'}.\n\n"
        f"Job link: {job.apply_url}\n\n"
        f"Best,\n"
        f"Your Name\n"
    )
    return job.email_contact, subject, body


def build_linkedin_people_post_draft(post: LinkedInPeoplePost) -> tuple[str, str, str]:
    role = post.inferred_role or "Product Manager role"
    company = f" at {post.inferred_company}" if post.inferred_company else ""
    subject = f"Interest in {role}{company}"
    body = (
        f"Hi,\n\n"
        f"I saw the LinkedIn post about the {role}{company} and wanted to reach out as requested.\n\n"
        f"My product background aligns through marketplace, ecommerce, consumer product, platform, and ML-driven customer experience work.\n\n"
        f"Post link: {post.post_url}\n"
        f"Apply link: {post.apply_url or 'Not found in post snippet'}\n\n"
        f"Best,\n"
        f"Your Name\n"
    )
    return post.email_contact, subject, body


def build_notification_email(
    jobs: list[JobPost],
    sheet_url: str,
    top_n: int,
    drafts_created: int,
    warnings: list[str],
    linkedin_people_posts_count: int = 0,
    unique_company_jobs_count: int = 0,
    unique_company_tab: str = "",
) -> tuple[str, str]:
    subject = f"Jobrun: {len(jobs)} PM jobs found"
    lines = [
        f"Found {len(jobs)} matching PM jobs.",
        f"LinkedIn people posts found: {linkedin_people_posts_count}",
        f"Gmail drafts created: {drafts_created}",
        f"Google Sheet: {sheet_url or 'not available'}",
    ]
    if unique_company_jobs_count:
        lines.append(
            f"Unique-company roles outside the last 2 run days: {unique_company_jobs_count}"
            + (f" (tab: {unique_company_tab})" if unique_company_tab else "")
        )
    lines.extend(
        [
            "",
            f"Top {min(top_n, len(jobs))} jobs:",
        ]
    )
    for index, job in enumerate(jobs[:top_n], start=1):
        lines.extend(
            [
                "",
                f"{index}. {job.title} - {job.company}",
                f"   Score: {job.score}",
                f"   Location: {job.location or job.remote_status}",
                f"   Visa: {job.visa_note}",
                f"   Apply: {job.apply_url}",
                f"   Why: {'; '.join(job.match_reasons[:3])}",
            ]
        )
    if warnings:
        lines.extend(["", "Warnings:"])
        lines.extend(f"- {warning}" for warning in warnings)
    return subject, "\n".join(lines)
