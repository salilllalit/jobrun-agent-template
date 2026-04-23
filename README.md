# Jobrun Template

Local job-search agent for PM and TPM candidates.

It searches public or API-backed job sources, filters and ranks roles against a candidate profile, writes results to Google Sheets, creates Gmail drafts only when a posting explicitly asks candidates to email someone, and sends a daily summary email to the account owner.

This template does not scrape LinkedIn. It does not auto-apply, auto-message, or send recruiter emails.

See [START_HERE.md](START_HERE.md) for the setup guide.

## What It Does

- Searches configured sources such as a16z, Built In, Greenhouse, Ashby, Lever, and RemoteOK.
- Filters for PM or TPM-style roles based on the configured keywords.
- Excludes jobs that explicitly say they do not sponsor visas.
- Supports location filters such as Remote US, Washington, and California.
- Ranks the best matches against the candidate profile.
- Writes a daily top-50 tab to Google Sheets.
- Optionally writes an all-matches tab.
- Writes a daily `Unique outside 2d YYYY-MM-DD` tab with one role per company that was not surfaced in the previous two run days.
- Creates Gmail drafts only when a job post explicitly asks candidates to email someone.
- Sends a daily notification email only to the configured owner email.

## Safety

- Recruiter emails are drafts only.
- The only sent email is the daily notification email to the configured owner.
- Google Sheets writes are restricted to the spreadsheet created by this setup.
- LinkedIn post support is manual-input only. No LinkedIn scraping is included.

## Main Files

- `run-job-agent.ps1` - manual run
- `run-job-agent-scheduled.ps1` - scheduled wrapper with logging
- `setup-google-oauth.ps1` - one-time Google OAuth setup
- `setup-daily-schedule.ps1` - daily Windows scheduled task at 3:00 AM local time
- `config/settings.json` - main configuration
- `config/resume_profile.txt` - fallback plain-text candidate profile
- `job_agent/` - Python source
- `tests/` - unit tests

## Manual Run

```powershell
.\run-job-agent.ps1
```

Dry run:

```powershell
.\run-job-agent.ps1 -DryRun
```

No-email run:

```powershell
.\run-job-agent.ps1 -NoEmail
```

All-matches tab:

```powershell
.\run-job-agent.ps1 -NoEmail -AllMatches
```

## Scheduled Run

```powershell
.\setup-daily-schedule.ps1
```

That creates a Windows Scheduled Task that runs every day at 3:00 AM local time with wake and retry enabled.
