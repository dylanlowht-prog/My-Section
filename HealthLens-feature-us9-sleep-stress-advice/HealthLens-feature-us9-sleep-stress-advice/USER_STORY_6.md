# User Story 6 — View Visual Progress Chart

Implements use case #6, pages 64–65 of FYP_26_S4_01.docx.
Install after User Stories 1–5. This package is an overlay, not a standalone app.

## Features

- Analytics navigation on authenticated pages and a protected /analytics page.
- Interactive Plotly charts for weight, sleep, steps, active minutes and stress level.
- Date-range filtering (default last 30 days, maximum 366 inclusive calendar dates).
- Latest, average and first-to-last change summaries; a table provides exact accessible values.
- Server-generated progress summary PDF for the selected range, including all available metric charts.
- Empty state prompts users to begin logging when no historical records exist.
- Authentication, account restrictions and US3 logout/session checks apply throughout.

Daily logging belongs to a later story, so this page has NO public logging/edit endpoint.
Registration weight is not invented into historical data. Existing accounts will initially see an
empty state unless they already have progress_logs records. An OPTIONAL demo script is included
for a disposable test account; no demo records are added automatically.

## Install into the team repository

Stop backend/frontend processes with Control+C and save files.
Create a branch from your working US5 branch, or updated main if US5 is merged:

```sh
cd ~/Documents/HealthLens
git status
git switch -c feature/progress-analytics
```

Save/commit any pending US5 changes before changing branches.
Unzip this update outside your repository, then copy INDIVIDUAL files:

| Update file | Destination inside HealthLens | Action |
| --- | --- | --- |
| backend/app/main.py | backend/app/main.py | Replace entire file. |
| backend/requirements.txt | backend/requirements.txt | Replace or merge new reportlab requirement. |
| backend/tests/test_analytics.py | backend/tests/test_analytics.py | Add. |
| backend/seed_demo_progress.py | backend/seed_demo_progress.py | Add, optional testing helper. |
| frontend/src/main.jsx | frontend/src/main.jsx | Replace entire file. |
| frontend/src/Analytics.jsx | frontend/src/Analytics.jsx | Add. |
| frontend/src/analytics.css | frontend/src/analytics.css | Add. |
| USER_STORY_6.md | USER_STORY_6.md | Add. |

Keep Profile.jsx, profile.css, Registration.jsx, earlier tests, database/configuration and all
other files. Replacement main.py and main.jsx retain functionality through User Story 5.
No new nested application directory is needed.

Install dependencies:

```sh
cd ~/Documents/HealthLens/backend
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
```

Expected: 84 passed if all earlier tests are present.

```sh
cd ~/Documents/HealthLens/frontend
npm install plotly.js-basic-dist-min
npm run build
```

This updates YOUR team's package.json and package-lock.json. Keep those updated files for Git.
Do not overwrite them with older package manifests from earlier ZIPs.

Charts load in a separate lazy-loaded bundle so login/profile do not load Plotly up front.
Vite may warn about the size of the chart bundle; the production build still succeeds.

## Start

Keep the SAME existing PostgreSQL container/database running in Docker Desktop.

Backend:

```sh
cd ~/Documents/HealthLens/backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8001
```

Frontend (separate terminal):

```sh
cd ~/Documents/HealthLens/frontend
npm run dev
```

Sign in at http://localhost:5173/login, then click Analytics in the top-right navigation.
Direct URL: http://localhost:5173/analytics.
Ollama and SMTP are not needed to view analytics or export PDF.
A new progress_logs table is created at backend startup. No existing account table/volume is replaced.
Never run docker compose down -v or change to a fresh database while upgrading existing accounts.

## Optional: display fictional data using a separate test account

Skip this section if you only want to check the empty state. DO NOT use your real account.

1. Register a disposable account, for example analytics-demo@example.com, using made-up health
   information. Registration still needs Ollama running, as in US1.
2. From the backend folder with its virtual environment activated:

   ```sh
   python seed_demo_progress.py --email analytics-demo@example.com --confirm-test-data
   ```

3. Sign in as that test account and open Analytics.

The helper deliberately writes 14 fictional daily records only after explicit confirmation.
Every inserted row has source=demo. The chart page and PDF visibly label demo data.
Existing rows are never overwritten; running it again for the same dates skips them.
It does not create accounts or alter health profiles/passwords. No seed script runs on startup.
The future daily-logging module can write real user records to the same model with source=user.

## Manual checks

| Action | Expected |
| --- | --- |
| Open Analytics for account without logs | Empty state, with no invented baseline data. |
| Open demo account's Analytics | Fictional data clearly labelled Demo. |
| Switch metric | Correct chart/unit/summary/table. |
| Apply a date range | Only inclusive dates in the selected range appear. |
| Choose range with no records | Empty state instead of an empty/misleading trend. |
| Start date after end date | Clear validation error. |
| Export PDF | Downloads a private progress report matching the APPLIED date range. |
| Export with no records | PDF states that no historical logs exist. |
| View as another account | No other account's records are shown. |
| Sign out and revisit Analytics | Redirect to login. |

## Data semantics and scope

- Calendar dates use Asia/Singapore. Default range ends today and starts 29 days earlier.
- Maximum selected interval is 366 inclusive dates; end date cannot be in the future.
- One record per account per calendar date, enforced by a unique database constraint.
- All five metrics are nullable; missing measurements/dates are gaps, never zero-filled.
- Zero steps or zero active minutes are real measurements and are included in averages.
- Averages use only recorded values for that metric. Changes need at least two measurements.
- Changes describe recorded observations; they do not prove recommendation effectiveness or
  provide medical interpretation. No goal/health-condition inference is added.
- Filtered summaries, charts and export resolve identity from the authenticated session.
- Reports contain health measurements: keep downloaded files private. They contain no email,
  password, session token or account identifier. API/PDF responses use no-store.
- SVG/image-to-PDF dependencies such as Kaleido are unnecessary. ReportLab draws report charts
  directly using the same filtered numerical data as the interactive view.

## API

GET /api/analytics/progress?start=YYYY-MM-DD&end=YYYY-MM-DD
returns the current account's sorted points, metric metadata, summaries and empty/demo indicators.

GET /api/analytics/report.pdf?start=YYYY-MM-DD&end=YYYY-MM-DD
returns an authenticated PDF attachment. Both dates are optional and use the defaults above.
There is no client-supplied user ID or unauthenticated report URL.

## Verification performed

- 84 backend tests passed (70 earlier cases plus 14 analytics cases).
- Tests use isolated SQLite and mocked AI/email, not the live PostgreSQL database.
- Coverage includes empty history, inclusive range/order, missing/zero values, summary calculations,
  single observations, invalid dates, PDF attachment/privacy, demo labels, account isolation,
  unauthenticated/expired/suspended sessions.
- React production build passed with Vite 6.4.6 and native config loader.
- A two-page PDF containing all five demo metrics was generated, text-extracted and visually
  inspected after rendering; no clipping/overlap was observed.
- Browser interactions and the live PostgreSQL schema upgrade remain manually untested.
- ReportLab 4.5.1 and Pillow 12.3.0 were used for backend checks.

## Save to GitHub

After installation and testing, from the repository root:

```sh
git add backend/app/main.py backend/requirements.txt backend/tests/test_analytics.py backend/seed_demo_progress.py frontend/src/main.jsx frontend/src/Analytics.jsx frontend/src/analytics.css frontend/package.json frontend/package-lock.json USER_STORY_6.md
git diff --cached --stat
git commit -m "Implement User Story 6: Progress analytics and PDF export"
git push -u origin feature/progress-analytics
```

Expect source, tests, guide and updated dependency manifests; never include .venv, node_modules,
.env, database files or exported health reports. Use feature/edit-user-profile as PR base if US5
is unmerged; otherwise use main. Production requires the previously documented secure cookies,
HTTPS, gateway rate limits, migrations and database backup/retention controls.
