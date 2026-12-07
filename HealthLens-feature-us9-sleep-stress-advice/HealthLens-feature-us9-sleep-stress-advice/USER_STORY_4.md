# User Story 4 — View User Profile

Implements #4 View User Profile, pages 59–60 of FYP_26_S4_01.docx.
This update builds on User Stories 1–3. It is an overlay, not a standalone application.

## What it adds

- A top-right View Profile link with a circle/person icon on authenticated pages.
- A protected /profile page showing the account's stored details, health information,
  goals, onboarding answers and account settings.
- Upload Profile Picture: choose and upload a PNG or JPEG, maximum 2 MB.
- Images are decoded and re-encoded as JPEG with metadata removed, EXIF orientation applied,
  dimensions checked (4096 pixels per side / 16 megapixels maximum) and resized to fit 1024x1024.
- Profile and image requests resolve the account from its session, not a client-supplied ID.
  Images are stored privately in PostgreSQL and served through an authenticated endpoint.
- Missing/expired authentication redirects the profile UI to login. Suspended accounts are blocked.
- US3 confirmation/cancel, sign-out broadcasting and session rechecks apply on the profile page too.

Registration never collected names or phone numbers, so those fields show Not provided.
No placeholder name/contact information is invented. Editing details remains User Story 5.
Passwords, password hashes, session/reset tokens and unrecognized profile keys are never returned.

## Install

1. Stop your frontend/backend processes with Control+C and save files.
2. In the existing team repository, create a new branch from your working US3 branch:

   ```sh
   cd ~/Documents/HealthLens
   git status
   git switch -c feature/view-user-profile
   ```

   If US3 is still unmerged, start on feature/user-logout. If merged, use updated main.
   Save/commit outstanding US3 changes before switching branches.

3. Extract the update OUTSIDE the repository. Copy individual files using this mapping:

| Update file | Destination inside HealthLens | Action |
| --- | --- | --- |
| backend/app/main.py | backend/app/main.py | Replace entire contents and save. |
| backend/requirements.txt | backend/requirements.txt | Replace or merge the new Pillow requirement. |
| frontend/src/main.jsx | frontend/src/main.jsx | Replace entire contents and save. |
| frontend/src/Profile.jsx | frontend/src/Profile.jsx | Add. |
| frontend/src/profile.css | frontend/src/profile.css | Add. |
| backend/tests/test_profile.py | backend/tests/test_profile.py | Add. |
| USER_STORY_4.md | USER_STORY_4.md | Add. |

Keep existing Registration.jsx, style.css, earlier tests, package manifests, Compose config and .env.
The replacement main.py includes US1, US2 and US3; do not append it to the old file.
No JavaScript package is added. Pillow is a new Python dependency for safe image handling.

4. Install the backend dependency and run all tests:

   ```sh
   cd ~/Documents/HealthLens/backend
   source .venv/bin/activate
   pip install -r requirements.txt
   python -m pytest -q
   ```

   Expected: 49 passed (existing 34 + 15 profile cases).

5. Run with your SAME existing PostgreSQL container/database:

   ```sh
   uvicorn app.main:app --reload --port 8001
   ```

   A new profile_avatars table is created on startup. The users table is unchanged.
   Existing accounts and stored profiles remain intact. Never remove your database volume.

6. In another terminal:

   ```sh
   cd ~/Documents/HealthLens/frontend
   npm run dev
   ```

7. Sign in at http://localhost:5173/login, then click View Profile at the top right.
   The direct profile URL is http://localhost:5173/profile.

## Manual checks

| Action | Expected result |
| --- | --- |
| Click top-right profile icon after login | Read-only profile displays your saved information. |
| Compare goals/health details with registration | Values match the saved account. |
| Upload a small PNG or JPEG | Avatar appears and survives page refresh. |
| Upload another picture | Replaces only your existing avatar. |
| Try a non-image or file above 2 MB | Clear error; previous avatar remains. |
| Sign out, then visit /profile | Redirects to login. |
| Cancel sign-out on profile | Profile stays open and session remains valid. |
| Sign in with a different account | That account's profile/avatar is shown; no other user's avatar is accessible. |

## Verification performed

- 49 backend tests passed with Pillow 12.3.0, using isolated SQLite and mocked AI/email.
- React production build passed with Vite 6.4.6 (`npm run build -- --configLoader native`).
- Tests cover saved-profile retrieval, secret-field exclusion, authentication, expired/suspended
  sessions, avatar persistence/replacement, account isolation, invalid/spoofed/oversized files,
  image-type normalization and origin validation.
- Browser interactions and a live PostgreSQL upgrade were not manually tested here.
- The dependency deprecation warning is from the existing FastAPI test stack and does not fail tests.

## API

| Method | Route | Purpose |
| --- | --- | --- |
| GET | /api/profile | Current user's whitelisted profile/account details. |
| PUT | /api/profile/avatar | Raw PNG/JPEG body; Content-Type must match actual format. |
| GET | /api/profile/avatar | Current user's private JPEG avatar, or 404 if none. |

No user ID is accepted by these endpoints. Cookies authenticate requests and writes require
APP_ORIGIN. Private responses use no-store. No health data is placed in browser localStorage.
No medical interpretation or automatic health advice is generated on this profile page.

For public deployment, retain the earlier HTTPS, secure-cookie, gateway rate-limit and migration
requirements. Maintain Pillow security updates and database backup/retention controls for images.

## Commit and pull request

From the repository root after testing:

```sh
git add backend/app/main.py backend/requirements.txt backend/tests/test_profile.py frontend/src/main.jsx frontend/src/Profile.jsx frontend/src/profile.css USER_STORY_4.md
git diff --cached --stat
git commit -m "Implement User Story 4: View user profile and upload avatar"
git push -u origin feature/view-user-profile
```

The staged list should have only these seven files, without .venv/node_modules/.env.
Use the US3 branch as PR base if it has not merged; otherwise use main.
