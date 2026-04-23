from __future__ import annotations

import urllib.parse

from .models import ContactCandidate, JobPost


def enrich_linkedin_contacts(job: JobPost, max_chars: int = 280) -> None:
    company = job.company.strip()
    title = job.title.strip()
    if not company:
        return

    contacts: list[ContactCandidate] = []
    poster_name = job.raw.get("poster_name")
    poster_url = job.raw.get("poster_url")
    if poster_name and poster_url:
        contacts.append(ContactCandidate(f"Job poster - {poster_name}", poster_url, "poster"))
    elif job.source.lower() == "linkedin" and job.apply_url:
        contacts.append(ContactCandidate("Job poster - check LinkedIn job page", job.apply_url, "poster"))

    contacts.extend(
        [
            ContactCandidate(
                "1st-degree PM connections",
                people_search_url(f'{company} product manager', network_first_degree=True),
                "first-degree",
            ),
            ContactCandidate(
                "Recruiters",
                people_search_url(f'{company} recruiter product manager'),
                "recruiter",
            ),
            ContactCandidate(
                "PM leaders / hiring managers",
                people_search_url(f'{company} head of product product leader'),
                "pm-leader",
            ),
            ContactCandidate(
                "Company PMs",
                people_search_url(f'{company} product manager'),
                "pm",
            ),
        ]
    )
    job.contacts = contacts
    job.connection_note = connection_note(company, title, max_chars=max_chars)


def people_search_url(query: str, network_first_degree: bool = False) -> str:
    params = {"keywords": query}
    if network_first_degree:
        params["network"] = '["F"]'
    return "https://www.linkedin.com/search/results/people/?" + urllib.parse.urlencode(params)


def connection_note(company: str, title: str, max_chars: int) -> str:
    note = (
        f"Hi, I saw the {title} role at {company}. "
        f"My PM background spans marketplace, ecommerce, and consumer products. "
        f"I'd love to connect and learn more about the team."
    )
    if len(note) <= max_chars:
        return note
    shorter = (
        f"Hi, I saw the {title} role at {company}. "
        f"My PM background spans marketplace/ecommerce/consumer products. "
        f"I'd love to connect."
    )
    if len(shorter) <= max_chars:
        return shorter
    return shorter[: max_chars - 3].rstrip() + "..."

