from __future__ import annotations

import re

from .models import JobPost


EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
ACTION_RE = re.compile(
    r"\b(email|e-mail|send|reach out|contact|resume|cv|cover letter|apply)\b",
    re.IGNORECASE,
)
SKIP_RE = re.compile(r"\b(no-?reply|donotreply|privacy|support|help|security|abuse)\b", re.IGNORECASE)


def enrich_email_contact(job: JobPost) -> None:
    text = job.combined_text
    for match in EMAIL_RE.finditer(text):
        email = match.group(0)
        if SKIP_RE.search(email):
            continue
        start = max(0, match.start() - 180)
        end = min(len(text), match.end() + 180)
        context = text[start:end]
        if ACTION_RE.search(context):
            job.email_contact = email
            job.email_context = context.strip()
            job.notes.append("Email instruction found")
            return

