# Project dashboard

A static overview of my GitHub repositories, rebuilt daily by GitHub Actions and
served at https://hjalves.github.io/.

## Setup (once)

1. **Token**: create a fine-grained personal access token at
   <https://github.com/settings/personal-access-tokens/new>
   - Repository access: **All repositories**
   - Permissions: **Contents: Read-only** (Metadata: Read-only is added automatically)
   - Optional: **Issues: Read-only**, to fill in the "Open issues" column
     for private repos (otherwise shown as "—")
2. **Secret**: in this repo, Settings → Secrets and variables → Actions →
   New repository secret, named `DASHBOARD_TOKEN`, holding the token.
3. **Pages**: Settings → Pages → Build and deployment → Source: **GitHub Actions**.
4. Actions → "Build project dashboard" → **Run workflow**.

Fine-grained tokens expire (one year at most); renew the secret when the
workflow starts failing with a 401.

## Files

- `scripts/build_data.py`: queries the GitHub API and writes `site/data.json`
- `site/index.html`: the dashboard page (no build step)
- `.github/workflows/dashboard.yml`: daily build and deploy

Note: the page is public, including the names, descriptions and latest commit
messages of private repositories.
