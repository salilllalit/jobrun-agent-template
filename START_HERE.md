# Start Here

## 1. Put your resume on this machine

Update the resume path in:

`config/settings.json`

If PDF parsing is weak for your resume, replace:

`config/resume_profile.txt`

with a short plain-English profile summary and important keywords.

## 2. Personalize the config

Open:

`config/settings.json`

Update at minimum:

- `resume_pdf_path`
- `google.notification_email`
- `search.keywords`
- `search.locations`
- `search.include_locations`
- `search.exclude_companies`

## 3. Decide whether this is PM or TPM

For TPM, use keywords like:

- `Technical Product Manager`
- `Senior Technical Product Manager`
- `Principal Technical Product Manager`
- `Platform Product Manager`
- `Infrastructure Product Manager`
- `API Product Manager`
- `Developer Platform Product Manager`
- `Data Platform Product Manager`

For PM, keep more marketplace, ecommerce, consumer, growth, and AI product terms.

## 4. Create Google OAuth credentials

In Google Cloud:

1. Create a Desktop App OAuth client
2. Download the OAuth JSON
3. Save it as:

   `config/google_client_secret.json`

There is an example file here:

`config/google_client_secret.example.json`

## 5. Run Google setup

```powershell
.\setup-google-oauth.ps1
```

This creates the sheet and stores local tokens.

## 6. Test a dry run

```powershell
.\run-job-agent.ps1 -DryRun
```

## 7. Run the real workflow

```powershell
.\run-job-agent.ps1
```

## 8. Turn on the daily schedule

```powershell
.\setup-daily-schedule.ps1
```

Default schedule:

- every day at `3:00 AM` local time

## 9. Share safely

Never commit these files:

- `config/google_client_secret.json`
- `data/google_token.json`
- `data/state.json`
- `data/seen_jobs.json`
- `data/seen_linkedin_people_posts.json`
- anything in `logs/`

The included `.gitignore` already blocks them.
