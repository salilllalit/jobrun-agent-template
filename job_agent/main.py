from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import ensure_directories, load_config, resolve_path
from .email_detection import enrich_email_contact
from .filters import filter_jobs
from .gmail import GmailClient, build_job_draft, build_linkedin_people_post_draft, build_notification_email
from .google_auth import GoogleAuthError, GoogleOAuth
from .google_sheets import GoogleSheetsClient
from .linkedin_people_posts import collect_linkedin_people_posts
from .linkedin_contacts import enrich_linkedin_contacts
from .matching import score_jobs
from .models import JobPost, slugify_key
from .resume import load_resume_profile
from .sources import SOURCE_REGISTRY
from .storage import LinkedInPeoplePostStore, SeenStore, write_run_log


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the local job-search agent.")
    parser.add_argument("--config", default="config/settings.json", help="Path to settings JSON.")
    parser.add_argument("--dry-run", action="store_true", help="Collect and rank jobs without Google writes.")
    parser.add_argument("--no-email", action="store_true", help="Skip Gmail drafts and notification email.")
    parser.add_argument("--setup-google", action="store_true", help="Run interactive Google OAuth setup and create the sheet.")
    parser.add_argument("--limit", type=int, default=0, help="Override max jobs for this run.")
    parser.add_argument("--write-all-matches", action="store_true", help="Write every ranked filtered match to a separate tab.")
    parser.add_argument("--all-matches-tab", default="", help="Optional tab name for --write-all-matches.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    config, root = load_config(args.config)
    ensure_directories(root)

    if args.setup_google:
        google_config = config["google"]
        auth = GoogleOAuth(
            resolve_path(root, google_config["client_secret_path"]),
            resolve_path(root, google_config["token_path"]),
        )
        return setup_google(auth, config, root)

    auth = None
    if not args.dry_run:
        google_config = config["google"]
        auth = GoogleOAuth(
            resolve_path(root, google_config["client_secret_path"]),
            resolve_path(root, google_config["token_path"]),
        )

    run_result = run_agent(args, config, root, auth)
    print_summary(run_result)
    return 0


def setup_google(auth: GoogleOAuth, config: dict, root: Path) -> int:
    try:
        access_token = auth.access_token(interactive=True)
        sheets = GoogleSheetsClient(
            access_token,
            resolve_path(root, config["google"]["state_path"]),
            config["google"]["spreadsheet_title"],
        )
        _, sheet_url = sheets.ensure_spreadsheet()
    except GoogleAuthError as exc:
        print(f"Google setup failed: {exc}", file=sys.stderr)
        return 2
    print("Google OAuth setup complete.")
    print(f"Google Sheet: {sheet_url}")
    return 0


def run_agent(args: argparse.Namespace, config: dict, root: Path, auth: GoogleOAuth | None) -> dict:
    warnings: list[str] = []
    tz = ZoneInfo(config.get("timezone", "America/Los_Angeles"))
    run_started_utc = datetime.now(timezone.utc)
    run_date_local = run_started_utc.astimezone(tz)
    run_date_key = run_date_local.strftime("%Y-%m-%d")

    resume_path = resolve_path(root, config["resume_pdf_path"])
    fallback_path = resolve_path(root, config.get("resume_text_fallback_path", "config/resume_profile.txt"))
    profile = load_resume_profile(resume_path, fallback_path=fallback_path)
    if profile.missing:
        warnings.append(f"Resume not found: {resume_path}")

    raw_jobs = collect_jobs(config, warnings)
    max_jobs = args.limit if args.limit > 0 else int(config["output"].get("max_jobs", 50))
    filtered_jobs, filter_warnings = filter_jobs(raw_jobs, config, now=run_started_utc)
    warnings.extend(filter_warnings)
    filtered_jobs = dedupe_jobs(filtered_jobs)
    filtered_jobs = maybe_add_backfill(raw_jobs, filtered_jobs, max_jobs, config, warnings, run_started_utc)
    filtered_jobs = dedupe_jobs(filtered_jobs)

    for job in filtered_jobs:
        enrich_email_contact(job)
        enrich_linkedin_contacts(
            job,
            max_chars=int(config.get("linkedin", {}).get("connection_note_max_chars", 280)),
        )

    ranked_jobs = score_jobs(filtered_jobs, profile, config)
    seen_store = SeenStore(root / "data" / "seen_jobs.json")
    new_jobs = seen_store.filter_new(ranked_jobs, run_date_key=run_date_key)
    selected_jobs = ranked_jobs[:max_jobs]
    linkedin_people_posts = collect_linkedin_people_posts(config, profile, selected_jobs, warnings)
    linkedin_post_store = LinkedInPeoplePostStore(root / "data" / "seen_linkedin_people_posts.json")

    sheet_url = ""
    drafts_created = 0
    all_matches_written = 0
    all_matches_tab = ""
    unique_company_written = 0
    unique_company_tab = ""
    unique_company_jobs = select_unique_company_jobs(
        ranked_jobs,
        seen_store,
        run_date_local,
        selected_jobs,
        config,
    )

    if not args.dry_run:
        if auth is None:
            raise GoogleAuthError("Google auth is required for non-dry runs.")
        access_token = auth.access_token(interactive=False)
        gmail = GmailClient(access_token, allowed_send_recipients=[config["google"]["notification_email"]])

        if not args.no_email:
            drafts_created = create_job_drafts(gmail, selected_jobs, warnings, seen_store, run_date_key)
            drafts_created += create_linkedin_people_post_drafts(
                gmail,
                linkedin_people_posts,
                warnings,
                linkedin_post_store,
                run_date_key,
            )

        sheets = GoogleSheetsClient(
            access_token,
            resolve_path(root, config["google"]["state_path"]),
            config["google"]["spreadsheet_title"],
        )
        sheet_url = sheets.write_daily_jobs(selected_jobs, run_date_local, linkedin_people_posts=linkedin_people_posts)
        if args.write_all_matches:
            all_matches_tab = args.all_matches_tab or f"All matches {run_date_key}"
            sheet_url = sheets.write_jobs_tab(ranked_jobs, all_matches_tab)
            all_matches_written = len(ranked_jobs)
        if unique_company_jobs:
            unique_company_tab = f"Unique outside 2d {run_date_key}"
            sheet_url = sheets.write_jobs_tab(unique_company_jobs, unique_company_tab)
            unique_company_written = len(unique_company_jobs)

        if not args.no_email:
            send_notification(
                gmail,
                selected_jobs,
                sheet_url,
                drafts_created,
                warnings,
                config,
                linkedin_people_posts,
                unique_company_jobs_count=unique_company_written,
                unique_company_tab=unique_company_tab,
            )

        seen_store.mark_seen(selected_jobs, run_date_key=run_date_key)
        linkedin_post_store.mark_seen(linkedin_people_posts, run_date_key=run_date_key)

    result = {
        "run_started_utc": run_started_utc.isoformat(),
        "raw_jobs": len(raw_jobs),
        "filtered_jobs": len(filtered_jobs),
        "new_jobs": len(new_jobs),
        "written_jobs": len(selected_jobs),
        "all_matches_written": all_matches_written,
        "all_matches_tab": all_matches_tab,
        "unique_company_written": unique_company_written,
        "unique_company_tab": unique_company_tab,
        "linkedin_people_posts": len(linkedin_people_posts),
        "drafts_created": drafts_created,
        "sheet_url": sheet_url,
        "warnings": warnings,
        "dry_run": args.dry_run,
        "top_jobs": [job_summary(job) for job in selected_jobs[:10]],
        "top_linkedin_people_posts": [linkedin_people_post_summary(post) for post in linkedin_people_posts[:10]],
    }
    log_path = write_run_log(root, result)
    result["log_path"] = str(log_path)
    return result


def collect_jobs(config: dict, warnings: list[str]) -> list[JobPost]:
    jobs: list[JobPost] = []
    enabled = config.get("sources", {}).get("enabled", [])
    for source_name in enabled:
        source_cls = SOURCE_REGISTRY.get(source_name)
        if not source_cls:
            warnings.append(f"Unknown source skipped: {source_name}")
            continue
        source = source_cls(config)
        try:
            source_jobs = source.collect(warnings)
            jobs.extend(source_jobs)
        except Exception as exc:
            warnings.append(f"{source_name} collector failed: {exc}")
    return jobs


def maybe_add_backfill(
    raw_jobs: list[JobPost],
    filtered_jobs: list[JobPost],
    max_jobs: int,
    config: dict,
    warnings: list[str],
    now: datetime,
) -> list[JobPost]:
    search = config.get("search", {})
    if len(filtered_jobs) >= max_jobs or not search.get("backfill_enabled", False):
        return filtered_jobs

    backfill_hours = int(search.get("backfill_freshness_hours", search.get("freshness_hours", 24)))
    if backfill_hours <= int(search.get("freshness_hours", 24)):
        return filtered_jobs

    backfill_jobs, _ = filter_jobs(
        raw_jobs,
        config,
        now=now,
        freshness_hours_override=backfill_hours,
        allow_uncertain_override=bool(search.get("backfill_allow_uncertain_freshness", False)),
    )
    merged = dedupe_jobs(filtered_jobs + backfill_jobs)
    added = len(merged) - len(filtered_jobs)
    if added > 0:
        warnings.append(
            f"Fresh 24h jobs were below {max_jobs}; added {added} backfill jobs from the last {backfill_hours // 24} days."
        )
    return merged


def dedupe_jobs(jobs: list[JobPost]) -> list[JobPost]:
    seen: set[str] = set()
    unique: list[JobPost] = []
    for job in jobs:
        fingerprint = job.fingerprint()
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        unique.append(job)
    return unique


def select_unique_company_jobs(
    ranked_jobs: list[JobPost],
    seen_store: SeenStore,
    run_date_local: datetime,
    selected_jobs: list[JobPost],
    config: dict,
) -> list[JobPost]:
    output = config.get("output", {})
    if not output.get("daily_unique_company_tab_enabled", False):
        return []

    limit = int(output.get("daily_unique_company_count", 10))
    lookback_days = max(1, int(output.get("daily_unique_company_lookback_days", 2)))
    excluded_dates = recent_run_dates(run_date_local, lookback_days)
    excluded_company_titles = {job.company_title_key() for job in selected_jobs}
    records = seen_store.data.get("company_title_keys", {})

    unique_jobs: list[JobPost] = []
    used_companies: set[str] = set()

    for job in ranked_jobs:
        company_title = job.company_title_key()
        if company_title in excluded_company_titles:
            continue
        if company_title_seen_recently(records.get(company_title), excluded_dates):
            continue
        company_key = slugify_key(job.company)
        if not company_key or company_key in used_companies:
            continue
        used_companies.add(company_key)
        unique_jobs.append(job)
        if len(unique_jobs) >= limit:
            break

    return unique_jobs


def recent_run_dates(run_date_local: datetime, lookback_days: int) -> set[str]:
    base_date = run_date_local.date()
    return {(base_date - timedelta(days=offset)).isoformat() for offset in range(max(1, lookback_days))}


def company_title_seen_recently(record: dict | str | None, excluded_dates: set[str]) -> bool:
    if not record:
        return False
    if isinstance(record, dict):
        values = [
            str(record.get("first_seen_run_date", "")),
            str(record.get("last_seen_run_date", "")),
            str(record.get("first_seen_at", ""))[:10],
            str(record.get("last_seen_at", ""))[:10],
        ]
        return any(value in excluded_dates for value in values if value)
    return str(record)[:10] in excluded_dates


def create_job_drafts(
    gmail: GmailClient,
    jobs: list[JobPost],
    warnings: list[str],
    seen_store: SeenStore,
    run_date_key: str,
) -> int:
    created = 0
    for job in jobs:
        if not job.email_contact:
            continue
        if seen_store.was_seen_today(job, run_date_key):
            job.notes.append("Gmail draft skipped: job already processed today")
            continue
        to, subject, body = build_job_draft(job)
        try:
            gmail.create_draft(to, subject, body)
            job.gmail_draft_created = True
            created += 1
        except Exception as exc:
            warnings.append(f"Gmail draft failed for {job.company} / {job.title}: {exc}")
    return created


def create_linkedin_people_post_drafts(
    gmail: GmailClient,
    posts: list,
    warnings: list[str],
    post_store: LinkedInPeoplePostStore,
    run_date_key: str,
) -> int:
    created = 0
    for post in posts:
        if not post.email_contact:
            continue
        if post_store.was_seen_today(post, run_date_key):
            post.notes.append("Gmail draft skipped: LinkedIn post already processed today")
            continue
        to, subject, body = build_linkedin_people_post_draft(post)
        try:
            gmail.create_draft(to, subject, body)
            post.gmail_draft_created = True
            created += 1
        except Exception as exc:
            warnings.append(f"Gmail draft failed for LinkedIn post {post.post_url}: {exc}")
    return created


def send_notification(
    gmail: GmailClient,
    jobs: list[JobPost],
    sheet_url: str,
    drafts_created: int,
    warnings: list[str],
    config: dict,
    linkedin_people_posts: list,
    unique_company_jobs_count: int = 0,
    unique_company_tab: str = "",
) -> None:
    recipient = config["google"]["notification_email"]
    top_n = int(config["output"].get("top_jobs_in_email", 10))
    subject, body = build_notification_email(
        jobs,
        sheet_url,
        top_n,
        drafts_created,
        warnings,
        linkedin_people_posts_count=len(linkedin_people_posts),
        unique_company_jobs_count=unique_company_jobs_count,
        unique_company_tab=unique_company_tab,
    )
    gmail.send_email(recipient, subject, body)


def job_summary(job: JobPost) -> dict[str, str | int]:
    return {
        "score": job.score,
        "title": job.title,
        "company": job.company,
        "location": job.location,
        "source": job.source,
        "apply_url": job.apply_url,
    }


def linkedin_people_post_summary(post) -> dict[str, str | int]:
    return {
        "score": post.score,
        "role": post.inferred_role,
        "company": post.inferred_company,
        "poster": post.poster_name,
        "post_url": post.post_url,
        "similar_job": post.similar_job,
    }


def print_summary(result: dict) -> None:
    print("Jobrun complete.")
    print(f"Raw jobs: {result['raw_jobs']}")
    print(f"Filtered jobs: {result['filtered_jobs']}")
    print(f"New jobs: {result['new_jobs']}")
    print(f"Written jobs: {result['written_jobs']}")
    if result.get("all_matches_written"):
        print(f"All matches written: {result['all_matches_written']} to tab '{result['all_matches_tab']}'")
    if result.get("unique_company_written"):
        print(
            f"Unique-company jobs written: {result['unique_company_written']} to tab '{result['unique_company_tab']}'"
        )
    print(f"LinkedIn people posts: {result['linkedin_people_posts']}")
    print(f"Gmail drafts created: {result['drafts_created']}")
    if result.get("sheet_url"):
        print(f"Google Sheet: {result['sheet_url']}")
    print(f"Run log: {result['log_path']}")
    if result.get("top_jobs"):
        print("")
        print("Top jobs:")
        for index, job in enumerate(result["top_jobs"], start=1):
            print(f"{index}. {job['score']} - {job['title']} - {job['company']} - {job['apply_url']}")
    if result.get("top_linkedin_people_posts"):
        print("")
        print("Top LinkedIn people posts:")
        for index, post in enumerate(result["top_linkedin_people_posts"], start=1):
            print(f"{index}. {post['score']} - {post['role']} - {post['company']} - {post['poster']} - {post['post_url']}")
    if result.get("warnings"):
        print("")
        print("Warnings:")
        for warning in result["warnings"]:
            print(f"- {warning}")


if __name__ == "__main__":
    raise SystemExit(main())
