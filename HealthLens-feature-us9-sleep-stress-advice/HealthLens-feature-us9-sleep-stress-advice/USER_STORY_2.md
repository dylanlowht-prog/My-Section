# HealthLens User Story 2 — Login

Implements the shared login use case (#2/#26, pages 54–55) from FYP_26_S4_01.docx.
This update contains US1 registration as well as login, so existing registration functionality stays available.

## Install into your existing repository

Unzip this package outside your Git repository first. Stop your running backend/frontend with Control+C.
Open the `healthlens-registration` directory INSIDE the team's HealthLens repository.
Copy these files from this package into that directory, replacing only their corresponding files:

- `backend/app/main.py`
- `frontend/src/main.jsx`
- `frontend/src/style.css`
- `frontend/vite.config.js`

Add these new files:

- `frontend/src/Registration.jsx`
- `backend/tests/test_login.py`
- `USER_STORY_2.md`
- `compose.mail.yaml` (optional local reset email testing)

The included `backend/.env.example` documents optional SMTP settings. Copy it if your existing
example has no custom team settings; otherwise merge its SMTP entries. Do not replace a real `.env`.
Do not copy `.venv`, `node_modules` or build output. Your existing package manifests and lockfile
can remain; no new Python or JavaScript dependency is required beyond US1.

Do not replace/delete the database or run `docker compose down -v`.
The original `users` table is unchanged. New account-access and reset-token tables are created
at backend startup. Existing US1 accounts become active ordinary users when first accessed.
No existing user is automatically made an administrator.

## Start and test

Open Docker Desktop and start the existing PostgreSQL container. If it is already running,
keep using it. A copied Compose project in a different folder may otherwise create a fresh volume;
use the same Compose project/container and DATABASE_URL as for your existing account.

From the existing registration backend folder:

```sh
source .venv/bin/activate
export OLLAMA_MODEL=llama3.2:3b
uvicorn app.main:app --reload --port 8001
```

From the existing registration frontend folder in a second terminal:

```sh
npm run dev
```

Visit http://localhost:5173/login and sign in using your existing registered email and password.
Ollama is needed only for NEW registrations, not login or password reset.
The frontend proxy uses backend port 8001; APP_ORIGIN defaults to http://localhost:5173.

Routes:

| Browser route | Behavior |
| --- | --- |
| `/` or `/register` | Original registration flow, now with sign-in link. |
| `/login` | Email/password and Remember me, redirects active sessions to the appropriate dashboard. |
| `/dashboard` | Authenticated user landing screen and sign-out button. |
| `/admin` | Admin landing screen backed by server-side role checks. Full management modules are separate. |
| `/forgot-password` | Request password-reset email. |
| `/reset-password#token=...` | Choose a new password using the emailed token. |

## Password reset testing without real email

Mailpit captures test messages locally and does not deliver to real mailboxes.
From the registration folder:

```sh
docker compose -f compose.mail.yaml up -d
```

Stop/restart the backend in its terminal with:

```sh
export SMTP_HOST=localhost
export SMTP_PORT=1025
export SMTP_STARTTLS=false
export SMTP_FROM=healthlens@localhost
uvicorn app.main:app --reload --port 8001
```

Open http://localhost:5173/forgot-password, enter your existing account email and submit.
Read the captured email at http://localhost:8025 and open its link. Set a new password, return
to login and verify the old password fails and the new password works.
If already signed in, sign out before testing login. Reset itself revokes all existing sessions.
SMTP must be configured to request reset emails; otherwise the API clearly returns 503.
Only one reset email is issued per account per minute. Later requests invalidate earlier links.
SMTP delivery is asynchronous; an accepted request does not guarantee delivery. Delivery failures
produce a generic backend error log without exposing email addresses or tokens.
Use a real authenticated STARTTLS SMTP service for production, never the local settings above.

## Behavior and security decisions

- Same generic `Invalid email or password` for incorrect passwords and unknown valid email addresses.
  The UI clears the password after a failed attempt.
- Cookie contains a random opaque session token; only its SHA-256 digest is stored in the database.
  HttpOnly, SameSite=Lax; set COOKIE_SECURE=true behind HTTPS in production.
- Without Remember me: browser-session cookie with a 24-hour server expiry. Browsers that restore
  sessions may restore session cookies; sign out explicitly on shared devices.
- Remember me: persistent cookie with a 30-day server expiry.
- Login replaces the current browser's old token. Sign-out deletes that token from the database.
- Five consecutive invalid passwords cause a 15-minute lock; successful login clears failures.
  Account status is disclosed only after a correct password. Suspended/admin-locked accounts stay blocked.
- Account status is checked for every protected API request, including existing sessions.
- Role and status live in a separate server-managed account_access table. They cannot be submitted
  through registration/login. Admin account creation/management is outside US2.
- Reset tokens are random, stored hashed, valid for 30 minutes, consumed once, and revoke all sessions.
  The token is in the URL fragment (not a query string), and the frontend removes it from the address
  bar after capturing it. Reloading the reset form then requires reopening the email link.
- Password reset clears temporary failed-login locks but preserves any admin-imposed status restriction.
- Added one supporting sign-out action to allow repeated login testing. US3's optional confirmation
  and other logout-specific flows remain separate.
- This prototype still requires gateway/IP rate limits, email verification, reviewed privacy copy,
  schema migrations and production operational controls before public release.

## Manual acceptance checks

| Check | Expected result |
| --- | --- |
| Correct existing credentials | Redirect to `/dashboard`. |
| Wrong password or unknown email | Same error, password cleared. |
| Refresh dashboard | Session retained. |
| Remember me | Cookie has 30-day Max-Age. |
| Sign out then revisit dashboard | Redirect to login. |
| Ordinary user opens `/admin` | Denied by backend. |
| Server-managed admin signs in | Redirect to `/admin`. |
| Suspended/locked account | Blocked with support message after correct password. |
| Five wrong passwords | Temporary lock; do not run repeatedly against your only test account. |
| Valid reset link | Password changed; old password/session no longer works. |
| Reuse/expired reset link | Rejected. |

Admin tests use test fixtures; production has no default admin credentials and no public role-promotion endpoint.

## Automated verification

From the existing registration backend folder with its virtual environment activated:

```sh
python -m pytest -q
```

Verified in the authoring environment: **28 backend tests passed** (15 registration, 13 login/reset cases).
Tests use isolated in-memory SQLite, mocked question generation and captured email delivery.
They do not use or modify your real account/database, send real emails or require Ollama.
They do not prove real SMTP delivery, live PostgreSQL lock/concurrency behavior or browser interactions.
Frontend production build passed with Vite 6.4.6 using `npm run build -- --configLoader native`.
The native loader avoided writing temporary config files into the read-only dependency installation used during verification.

## Save to GitHub

After copying and testing in your repository, use a new branch (after the US1 PR is merged),
or branch from your existing registration feature branch if it is still awaiting review:

```sh
git switch -c feature/user-login
git status --short
```

Stage only the changed source files and instructions listed above, inspect the staged diff,
commit with `Implement HealthLens login and password reset`, then push your new branch and open a PR.
Never commit `.env`, virtual environments or local database files.
