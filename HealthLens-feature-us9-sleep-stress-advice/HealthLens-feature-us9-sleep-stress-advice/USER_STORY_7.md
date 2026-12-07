# User Story 7 — View Meal and Dietary Suggestions

Implements #7, pages 66–67 of FYP_26_S4_01.docx. Install after User Stories 1–6.
This is an overlay update, not a standalone application.

## Included behavior

- Dietary Recommendations link on the dashboard and authenticated navigation.
- A protected /dietary page with daily/weekly meal ideas, ingredients and preparation notes.
- Keyword search across meal titles, ingredients and meal slots.
- A unique ingredient checklist for the filtered WEEK, without invented shopping quantities.
- General dietary guidelines and links to authoritative sources.
- Baseline general ideas and a profile-review prompt when age/height/weight/goals are missing.
- Guidance-only fallback when allergy or dietary entries cannot be reliably interpreted.
- Per-account weekly schedule persistence. Relevant profile changes regenerate the schedule.
- Current-session authentication, account restrictions and the earlier logout behavior apply.

## Important scope and limitations

This is a deterministic, rule-based catalogue matcher. It is NOT a trained nutrition model,
dietitian-reviewed menu, calorie prescription or medical diet. The UI labels the method explicitly.
The general guidance sources do not clinically validate every recipe or the matching algorithm.
The initial catalogue contains vegetarian and vegan options; standard diets can also use them.
Suggestions are general ideas for one adult; portions and grocery quantities are not calculated.
No medical-condition interpretation, weight-loss target or clinical nutrition advice is generated.

Supported exact dietary entries (case-insensitive): standard/no restriction/none/balanced/omnivore,
vegetarian, vegan, dairy-free and gluten-free. These are individual entries, not combined free text.
Unsupported restrictions, including halal certification or therapeutic diets, get guidance only.
The prototype does not certify ingredients as halal, gluten-free, allergen-free or otherwise suitable.

Allergy parsing accepts explicit lists separated by commas, semicolons, slashes or "and".
Supported common names are listed in backend/app/dietary.py; examples are soy, milk, eggs,
peanuts, nuts, wheat, gluten, oats, sesame, fish and shellfish. Broad nut entries conservatively
exclude peanuts too. Other explicitly listed catalogue categories are also supported.
An exact None / No allergies / No known allergies / No food allergies / Nil / N/A entry
indicates that the user reports no known allergies.

Unrecognized foods, uncertain descriptions or negations cause the system to HOLD meal suggestions,
not silently assume safety. Every product label and actual preparation still needs checking:
matching declared ingredient categories cannot verify brands, hidden ingredients or cross-contact.
Do not use this catalogue as an allergy-safety decision system.

Diet/allergy fields currently originate in registration. The profile link lets users review them;
editing health/diet fields belongs to the later health-data editing story. No new health-editing
endpoint is introduced here. Use separate disposable accounts to manually test different inputs.

## Install into existing HealthLens repository

Stop backend/frontend servers with Control+C, save files and create a feature branch from your
working US6 branch (or updated main if US6 is merged):

```sh
cd ~/Documents/HealthLens
git status
git switch -c feature/dietary-recommendations
```

Save/commit unfinished US6 changes before switching branches.
Extract this ZIP OUTSIDE the repository. Copy individual files into matching destinations:

| Update file | Destination inside HealthLens | Action |
| --- | --- | --- |
| backend/app/main.py | backend/app/main.py | Replace entire contents and save. |
| backend/app/dietary.py | backend/app/dietary.py | Add. |
| backend/tests/test_dietary.py | backend/tests/test_dietary.py | Add. |
| frontend/src/main.jsx | frontend/src/main.jsx | Replace entire contents and save. |
| frontend/src/Dietary.jsx | frontend/src/Dietary.jsx | Add. |
| frontend/src/dietary.css | frontend/src/dietary.css | Add. |
| USER_STORY_7.md | USER_STORY_7.md | Add. |

Keep all earlier modules (especially Analytics.jsx, Profile.jsx and Registration.jsx), tests,
package manifests, dependencies, configuration and database volumes. The updated main.py imports
the new dietary.py, so copy BOTH backend files. Do not append code to the old main.py or create
another nested application directory.

No new dependency is needed beyond US6. Keep the same existing PostgreSQL container/database.
A meal_schedules table is created on startup; no existing user/health tables are replaced.
Never delete database volumes during this update.

## Tests and run

```sh
cd ~/Documents/HealthLens/backend
source .venv/bin/activate
python -m pytest -q
uvicorn app.main:app --reload --port 8001
```

Expected: 108 passed when all earlier tests remain present.
In another terminal:

```sh
cd ~/Documents/HealthLens/frontend
npm run dev
```

Open http://localhost:5173/login, sign in and click Dietary Recommendations.
Direct URL: http://localhost:5173/dietary. No Ollama, SMTP or external AI call is needed for this page.
Registration still requires Ollama to generate its onboarding questions, as before.

## Manual acceptance checks

| Check | Expected |
| --- | --- |
| Account with diet No restriction and allergies None | Seven days, breakfast/lunch/dinner each day. |
| Switch to Daily | Only the selected day's suggestions appear. |
| Search tofu | Matching titles/ingredients only; schedule remains stored unfiltered. |
| Search an unmatched keyword | Clear no-match message. |
| Choose another week | Displays that week's Monday–Sunday schedule. |
| Account with vegan diet | Catalogue entries containing eggs/milk are excluded. |
| Recognized allergy such as soy | Declared soy entries excluded, plus product-label caution. |
| Unknown allergy entry such as Not sure | Guidance only and profile-review prompt. |
| Missing profile metrics | Baseline guidance mode and update prompt. |
| Sign out and revisit /dietary | Redirect to login. |
| Sign in as a different account | Retrieves only that account's schedule. |

Baseline guidance for missing metrics is implemented and tested by removing metrics in an isolated
test database. Normal registration requires these values, so do not remove real data just to test it.

## API and persistence

GET /api/dietary/plan?week=YYYY-MM-DD&q=keyword

The optional week date selects the Monday–Sunday week containing that date. Default is this week
in Asia/Singapore. The date must be within the past 366 days or next 90 days. Search is optional,
case-insensitive, limited to 100 characters and uses plain string matching, not SQL interpolation.

The current account is taken from its session. A signature of diet, allergies, age, height, weight,
goals and catalogue version invalidates a stale cached schedule. A unique user/week constraint and
user-row lock serialize first-generation requests. Search filters the response only, not the stored
plan. Personal identifiers, passwords and tokens are not part of the plan or sent to external services.
There is no client-supplied user ID, no default seeded menu for all accounts and no public write API.
Schedules are generated/stored on the first authenticated read for each week.

## General-guidance sources

- HealthHub, Plan Your Meals with My Healthy Plate:
  https://www.healthhub.sg/well-being-and-lifestyle/food-diet-and-nutrition/plan-your-meals-with-my-healthy-plate
- Food Standards Scotland, Cooking for people with allergies:
  https://www.foodstandards.gov.scot/consumer-advice/food-safety/food-allergies/cooking-for-people-with-allergies

These sources inform only the general plate and ingredient/cross-contact guidance. Recipes,
filter rules and explanations are prototype implementation choices, not clinical validation.

## Verification performed

- 108 backend tests passed: existing 84 plus 24 dietary cases.
- Tests cover weekly structure, stable persisted plans, profile-change refresh, baseline fallback,
  search/no-match behavior, supported diet/allergy exclusions, uncertain allergies, unsupported diets,
  ingredient checklist, invalid filters and unauthenticated/expired/suspended/cross-account access.
- Tests use isolated SQLite, mocked AI/email and generated profiles; no real health data is changed.
- React production build passed with Vite 6.4.6/native config loader. The existing chart-bundle size
  warning is non-fatal and unrelated to this small lazy-loaded dietary component.
- Manual browser interaction and a live PostgreSQL upgrade remain untested here.
- Production needs the previously documented HTTPS, rate limits, migrations and privacy controls,
  plus a clinically reviewed catalogue and a structured allergy/diet collection workflow.

## Save to GitHub

From the repository root after local verification:

```sh
git add backend/app/main.py backend/app/dietary.py backend/tests/test_dietary.py frontend/src/main.jsx frontend/src/Dietary.jsx frontend/src/dietary.css USER_STORY_7.md
git diff --cached --stat
git commit -m "Implement User Story 7: Meal and dietary suggestions"
git push -u origin feature/dietary-recommendations
```

Expect these seven files only, not .venv, node_modules or .env. Use feature/progress-analytics as
PR base if US6 is awaiting merge; otherwise use main.
