# User Story 3 — Logout (User and Admin)

Extends the US2 app to match #3/#27 on pages 57–58 of FYP_26_S4_01.docx.
This is an overlay update, not a standalone app. Install after User Stories 1 and 2.

## Install into your team repository

Your current project has backend/ and frontend/ directly inside ~/Documents/HealthLens.
Stop your frontend and backend servers with Control+C and save all files first.

From your HealthLens repository, create a separate branch based on your working US2 code:

```sh
git status
git switch -c feature/user-logout
```

If US2 is not merged, branch from feature/user-login. If it is merged, use an updated main.
Do not switch away from uncommitted changes without saving/committing them first.

Copy the following INDIVIDUAL files from this update into matching locations:

| Update file | Destination relative to HealthLens | Action |
| --- | --- | --- |
| backend/app/main.py | backend/app/main.py | Replace the whole file. |
| frontend/src/main.jsx | frontend/src/main.jsx | Replace the whole file. |
| backend/tests/test_logout.py | backend/tests/test_logout.py | Add new file. |
| USER_STORY_3.md | USER_STORY_3.md | Add new file. |

Keep Registration.jsx, style.css, requirements.txt, package manifests, database configuration,
.env, virtual environment and other existing files. No dependencies or database schema changes
are required. This main.py includes the earlier registration/login/reset functionality.
Do not replace entire directories or delete database volumes.

## Run

Open Docker Desktop and start the same existing PostgreSQL container you used for login.
In one terminal:

```sh
cd ~/Documents/HealthLens/backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8001
```

In another:

```sh
cd ~/Documents/HealthLens/frontend
npm run dev
```

Open http://localhost:5173/login. Ollama and SMTP are not needed for login/logout.

## Implemented behavior

- Sign out asks `Sign out of HealthLens?` using the browser's native confirmation dialog.
- Cancel closes the prompt and makes no logout request, keeping the account signed in.
- Confirm calls POST /api/auth/logout and removes the current active session from the database.
- The server clears the HttpOnly session cookie, including Remember me cookies.
- Expired/missing sessions return success and clear the cookie without trying to invalidate an
  already unusable session. Expired database rows remain for routine cleanup.
- The browser clears its in-memory account state and replaces the dashboard history entry with
  /login?logged_out=1, displaying `You have been successfully logged out.`
- Backend protected routes reject replay of the revoked token.
- Same-origin open dashboard tabs receive a sign-out broadcast where BroadcastChannel is supported.
  Tabs also recheck authentication when focused/visible. This covers browsers without BroadcastChannel.
- History-cached dashboards revalidate on restoration; API responses use Cache-Control: no-store.
- Failed network requests show a retry message instead of falsely claiming logout succeeded.
- User and admin accounts use the same logout flow.
- Other devices' independent sessions remain valid: this story ends the CURRENT session.
- The app stores no credentials/health data in localStorage or sessionStorage, so there is no such
  application storage to remove. It does not clear unrelated site/browser storage.

## Test

```sh
cd ~/Documents/HealthLens/backend
source .venv/bin/activate
python -m pytest -q
```

Expected: 34 tests passed (existing 28 plus 6 logout cases). The tests use temporary in-memory
SQLite and mock question/email providers. They do not modify your real database or account.
Verified here: all 34 passed and the React production build passed with Vite's native config loader.

Backend tests cover user/admin logout, token deletion/replay, cookie clearing, expired sessions,
missing/repeated logout, preservation of other-device sessions and cross-origin rejection.
Browser confirmation, cancel, multi-tab behavior and history restoration still need manual checking.

| Manual check | Expected result |
| --- | --- |
| Sign in, click Sign out, choose Cancel | Dashboard stays open; refresh still signed in. |
| Click Sign out and confirm | Login page and success message. |
| Reopen /dashboard after sign-out | Redirect to login. |
| Open dashboard in two tabs, sign out from one | Other tab redirects, or rechecks when focused. |
| Use browser Back after sign-out | No usable authenticated dashboard; request is rejected or redirects. |
| Repeat with Remember me enabled | Session cookie is still cleared and sign-in is required. |
| Stop backend, confirm sign-out | Error shown; never claims server session was revoked. |

An already expired session case is automated; no need to wait 24 hours to test it manually.
A browser can briefly show a previously rendered history snapshot before JavaScript revalidation;
server-side access always requires a live session. A complete browser privacy audit is outside
this prototype's tests.

## Save to GitHub after testing

From the repository root:

```sh
git add backend/app/main.py backend/tests/test_logout.py frontend/src/main.jsx USER_STORY_3.md
git diff --cached --stat
git commit -m "Implement confirmed logout and expired-session handling"
git push -u origin feature/user-logout
```

Use the login branch as the PR base if US2 is still awaiting merge; otherwise use main.
The commit should contain these four files only, without .venv, node_modules or .env.
