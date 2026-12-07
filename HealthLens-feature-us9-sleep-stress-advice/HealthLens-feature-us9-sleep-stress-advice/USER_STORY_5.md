# User Story 5 — Edit Personal Details

Implements #5 Edit Personal Detail on User Profile (pages 61–63 of FYP_26_S4_01.docx).
Install after User Stories 1–4. This is an overlay, not a standalone application.

## Behavior

- On /profile click the pencil-labelled Edit Profile button.
- Edit name, phone number and address. Blank values are allowed and display as Not provided.
- Click Save Changes. The form validates the input and shows a review step.
- Enter the CURRENT password and click Confirm and Save.
- The backend validates the request, checks the password and saves only the allowed fields.
- The updated read-only profile and success message appear immediately.
- Cancel Edits at either stage discards the draft without an API write. Back to editing keeps the draft.
- Wrong password or invalid input leaves the saved data untouched and shows a clear error.
- Health data, goals, questionnaire answers, avatar, consent records and account role are preserved.

The Reset Password button opens an authenticated password-change form. It checks the current
password, a new 12–128-character password and matching confirmation. Success revokes ALL login
sessions and pending reset links, clears the cookie and returns to login with a message.
This does not require SMTP. The separate email-reset link still uses the existing US2 SMTP flow.
Passwords are hashed with Argon2; no raw passwords are saved to the database or browser storage.

Scope choices: email remains read-only until a separate email-verification flow exists.
Health-data editing belongs to its separate story. Role/status and user IDs cannot be submitted.
Name/phone/address are stored in the existing profile JSON; there is no database migration.

## Install into your existing team repository

Stop the frontend/backend with Control+C and save all files. Use the same HealthLens project
as the tested US4 app: ~/Documents/HealthLens with backend/ and frontend/ directly inside it.

Create a branch from the working profile branch (or updated main if US4 is merged):

```sh
cd ~/Documents/HealthLens
git status
git switch -c feature/edit-user-profile
```

Commit any unfinished US4 work before changing branches. Extract this ZIP outside the repository.
Copy the INDIVIDUAL files into matching destinations, replacing the full contents where indicated:

| Update file | Destination inside HealthLens | Action |
| --- | --- | --- |
| backend/app/main.py | backend/app/main.py | Replace. |
| frontend/src/main.jsx | frontend/src/main.jsx | Replace. |
| frontend/src/Profile.jsx | frontend/src/Profile.jsx | Replace. |
| frontend/src/profile.css | frontend/src/profile.css | Replace. |
| backend/tests/test_edit_profile.py | backend/tests/test_edit_profile.py | Add. |
| USER_STORY_5.md | USER_STORY_5.md | Add. |

Save each replaced file with Command+S. Keep all other source files, tests, dependencies,
configuration and database volumes. Do not copy this update into a new nested application folder.
The replacement files include all earlier functionality through US4.

## Run tests

```sh
cd ~/Documents/HealthLens/backend
source .venv/bin/activate
python -m pytest -q
```

Expected: 70 passed, provided you kept all earlier test files. No new dependency is needed beyond
US4 (including Pillow). Tests use temporary SQLite and mocked AI/email, not the live database.
If Pillow is missing, run pip install -r requirements.txt using the US4 requirements file.

## Run application

Keep your SAME existing PostgreSQL container running in Docker Desktop. From the activated backend:

```sh
uvicorn app.main:app --reload --port 8001
```

In a second terminal:

```sh
cd ~/Documents/HealthLens/frontend
npm run dev
```

Open http://localhost:5173/login, sign in, click View Profile and then Edit Profile.
Ollama and SMTP are not needed for editing personal details or authenticated password change.
Do not start a new empty database or delete the existing volume.

## Manual acceptance checks

| Check | Expected |
| --- | --- |
| Edit name/phone/address, then Cancel Edits | Original values remain. |
| Save valid details, enter correct current password | Success and updated profile. |
| Refresh profile | Saved values persist. |
| Enter letters in phone number | Validation error; no save. |
| Save with wrong current password | Error and no stored change. |
| Check health data/avatar after editing | Existing values preserved. |
| Reset Password with mismatched confirmation | Blocked. |
| Change password using correct current password | Redirect to sign-in; old password fails, new password works. |
| Open profile after logout | Redirect to login. |

Failed reauthentication shares the account's existing brute-force protection: five wrong-password
attempts cause a 15-minute temporary lock. Test only one or two failures manually, or use a disposable test account.

## API

PUT /api/profile accepts JSON containing name, phone, address and current_password.
All four fields are required; blank name/phone/address values clear the corresponding optional value.
Unexpected fields such as role, email, age or user_id are rejected. Passwords are not echoed in errors.

POST /api/auth/change-password accepts current_password, new_password and confirm_password.
On success all sessions and reset links are revoked and the user must sign in again.
Both endpoints require an authenticated session and matching APP_ORIGIN header on browser writes.
Profile changes resolve identity from the session, never a submitted user ID.

Limits: name up to 100 characters, phone up to 30 characters with 7–20 digits and optional +/space/
parentheses/dot/hyphen formatting, address up to 500 characters. Optional fields may be blank.

## Verification

- 70 backend tests passed: all 49 earlier cases plus 21 edit-profile/password-change cases.
- React production build passed with Vite 6.4.6 using its native config loader.
- Tests cover persistence, preserved data, wrong passwords, invalid inputs, privilege/identity
  field rejection, optional field clearing, unauthenticated/expired/suspended sessions, origin
  checks, brute-force protection and password-change session/reset-link revocation.
- Browser interactions, cancellation and a live PostgreSQL run still require manual testing.
- The existing test-client dependency warning does not fail the tests.

## Commit / PR

After local verification, run from the repository root:

```sh
git add backend/app/main.py backend/tests/test_edit_profile.py frontend/src/main.jsx frontend/src/Profile.jsx frontend/src/profile.css USER_STORY_5.md
git diff --cached --stat
git commit -m "Implement User Story 5: Edit personal details with reauthentication"
git push -u origin feature/edit-user-profile
```

Expect six source/test/guide files; never include .venv, node_modules or .env.
Use feature/view-user-profile as PR base if US4 is unmerged; otherwise use main.
Public deployment still requires the previously documented HTTPS/secure-cookie, gateway rate-limit,
schema migration and account-management controls.
