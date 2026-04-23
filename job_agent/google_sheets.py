from __future__ import annotations

import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Any

from .linkedin_people_posts import POST_HEADERS
from .models import JobPost, LinkedInPeoplePost
from .storage import read_json, write_json
from .utils.http import get_json, post_json


HEADERS = [
    "Rank",
    "Job title",
    "Company",
    "Location",
    "Remote/hybrid/onsite",
    "Date posted",
    "Apply link",
    "Source",
    "Visa note",
    "Match score",
    "Why it matches the resume",
    "LinkedIn people to contact",
    "LinkedIn connection note",
    "Email contact found",
    "Gmail draft created",
    "Notes",
]


class GoogleSheetsClient:
    def __init__(self, access_token: str, state_path: Path, spreadsheet_title: str):
        self.access_token = access_token
        self.state_path = state_path
        self.spreadsheet_title = spreadsheet_title
        self.state = read_json(state_path, {})

    def ensure_spreadsheet(self) -> tuple[str, str]:
        spreadsheet_id = self.state.get("spreadsheet_id")
        if spreadsheet_id:
            try:
                sheet = self._get_spreadsheet(spreadsheet_id)
                return spreadsheet_id, sheet.get("spreadsheetUrl", self.state.get("spreadsheet_url", ""))
            except Exception:
                self.state.pop("spreadsheet_id", None)
                self.state.pop("spreadsheet_url", None)

        payload = {"properties": {"title": self.spreadsheet_title}}
        created = post_json("https://sheets.googleapis.com/v4/spreadsheets", self.access_token, payload)
        spreadsheet_id = created["spreadsheetId"]
        spreadsheet_url = created.get("spreadsheetUrl", "")
        self.state["spreadsheet_id"] = spreadsheet_id
        self.state["spreadsheet_url"] = spreadsheet_url
        write_json(self.state_path, self.state)
        return spreadsheet_id, spreadsheet_url

    def write_daily_jobs(
        self,
        jobs: list[JobPost],
        run_date: datetime,
        linkedin_people_posts: list[LinkedInPeoplePost] | None = None,
    ) -> str:
        spreadsheet_id, spreadsheet_url = self.ensure_spreadsheet()
        self._assert_expected_spreadsheet(spreadsheet_id)
        tab_name = run_date.strftime("%Y-%m-%d")
        self._ensure_sheet(spreadsheet_id, tab_name)
        rows: list[list[Any]] = [HEADERS]
        rows.extend(job.to_row(index + 1) for index, job in enumerate(jobs))
        if linkedin_people_posts:
            rows.extend([[], ["Top 20 LinkedIn People Posts"], POST_HEADERS])
            rows.extend(post.to_row(index + 1) for index, post in enumerate(linkedin_people_posts))
        self._clear_values(spreadsheet_id, tab_name)
        self._write_values(spreadsheet_id, tab_name, rows)
        return spreadsheet_url

    def write_jobs_tab(self, jobs: list[JobPost], tab_name: str) -> str:
        spreadsheet_id, spreadsheet_url = self.ensure_spreadsheet()
        self._assert_expected_spreadsheet(spreadsheet_id)
        self._ensure_sheet(spreadsheet_id, tab_name)
        rows: list[list[Any]] = [HEADERS]
        rows.extend(job.to_row(index + 1) for index, job in enumerate(jobs))
        self._clear_values(spreadsheet_id, tab_name)
        self._write_values(spreadsheet_id, tab_name, rows)
        return spreadsheet_url

    def _assert_expected_spreadsheet(self, spreadsheet_id: str) -> None:
        expected_id = self.state.get("spreadsheet_id")
        if expected_id and spreadsheet_id != expected_id:
            raise RuntimeError("Refusing to write to an unexpected spreadsheet ID.")

    def _get_spreadsheet(self, spreadsheet_id: str) -> dict[str, Any]:
        fields = urllib.parse.quote("spreadsheetId,spreadsheetUrl,properties.title,sheets.properties", safe=",")
        url = f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}?fields={fields}"
        return get_json(url, self.access_token)

    def _ensure_sheet(self, spreadsheet_id: str, tab_name: str) -> None:
        spreadsheet = self._get_spreadsheet(spreadsheet_id)
        existing = {
            sheet.get("properties", {}).get("title")
            for sheet in spreadsheet.get("sheets", [])
        }
        if tab_name in existing:
            return
        payload = {"requests": [{"addSheet": {"properties": {"title": tab_name}}}]}
        post_json(
            f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}:batchUpdate",
            self.access_token,
            payload,
        )

    def _clear_values(self, spreadsheet_id: str, tab_name: str) -> None:
        encoded_range = urllib.parse.quote(f"{tab_name}!A:Z", safe="")
        post_json(
            f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}/values/{encoded_range}:clear",
            self.access_token,
            {},
        )

    def _write_values(self, spreadsheet_id: str, tab_name: str, rows: list[list[Any]]) -> None:
        encoded_range = urllib.parse.quote(f"{tab_name}!A1", safe="")
        payload = {"range": f"{tab_name}!A1", "majorDimension": "ROWS", "values": rows}
        url = (
            f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}/values/"
            f"{encoded_range}?valueInputOption=RAW"
        )
        post_json(url, self.access_token, payload, method="PUT")
