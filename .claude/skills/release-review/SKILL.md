---
name: release-review
description: Review Scraping Hub before a merge or release. Use when asked to check, review or prepare a release. Runs the project's own checks, reviews the diff for the risks listed here, and stops before any deployment.
---

# Release review: Scraping Hub

Input: a branch or commit to compare with (default `origin/main`).

## Steps

1. Run `git status --short` and `git diff <base>...HEAD`. Name any uncommitted files; they are not part of the release.
2. Run the checks:

   ```
   cd server && .venv\Scripts\python -m pytest -q
   cd admin && npm run verify
   cd client && npm run lint && npm run build
   ```

   The server tests use a throwaway database and made-up logins (`server/tests/conftest.py`), never `server/.env`.

3. Review the diff for the risks below, and for secrets or personal data. Give a secret's file and line, never its value.
4. Report findings by severity with file and line, then each command with its real result. List skipped checks as not checked.

## Look closely at

- Stopping a run: no handler may swallow `StopRequested` or `StopScraping`.
- A failed page or filter must show as incomplete, never as "no bids".
- `admin/src/lib/shc1.ts` and `server/app/core/credentials_file.py` must keep the same file format.
- Account rules exist twice, in `admin/src/lib` and `server/app/core/accounts.py`. Change both.
- Do not start a live scrape as part of a review.

## Limits

- Stop after the report. Pushing, deploying, migrations and messages each need the user's go-ahead.
- If a check fails, report the output. Do not skip the test or loosen it.
- To remove this skill, delete this folder. Nothing runs it automatically.
