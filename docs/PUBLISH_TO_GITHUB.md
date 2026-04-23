# Publish To GitHub

## Option 1: GitHub Web

1. Create a new GitHub repository
2. Upload the contents of this folder
3. Make sure these files are not included:
   - `config/google_client_secret.json`
   - `data/google_token.json`
   - `data/state.json`
   - `data/seen_jobs.json`
   - `data/seen_linkedin_people_posts.json`
   - `logs/`

## Option 2: Git command line

From this folder:

```powershell
git init
git add .
git commit -m "Initial public template"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO.git
git push -u origin main
```

## Option 3: GitHub Desktop

1. Open GitHub Desktop
2. Add existing repository
3. Select this folder
4. Publish repository
5. Keep it public only after confirming the ignored credential files are absent
