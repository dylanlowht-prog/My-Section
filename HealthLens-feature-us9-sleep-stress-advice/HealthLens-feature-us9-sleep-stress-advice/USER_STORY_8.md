# User Story 8 — Browse Health Articles and News

Implements #8, pages 68–69 of FYP_26_S4_01.docx. Install after User Stories 1–7.
This is an overlay update, not a standalone application.

## Included behavior

- Health Articles link in authenticated dashboard navigation.
- Protected /articles page showing titles, summaries, categories and source metadata.
- Nutrition, Fitness, Sleep and Mental Health filters, plus All articles.
- Keyword search across titles/summaries and six-item pagination for a growing catalogue.
- Click Read article to retrieve and display its content within HealthLens.
- Source attribution and an external original-source link on the detail page.
- Empty category: "No articles found for this category" and option to view all articles.
- Missing/unavailable article: "This article is currently unavailable" and return to the list.
- Source-check date labels, without inventing publication dates or news freshness.
- Earlier authentication, session checks and confirmed logout apply on article pages.

## Content scope

The initial catalogue contains FOUR ORIGINAL HealthLens educational summaries, one per category,
with source links to HealthHub, WHO and NHS. They are paraphrased educational content, not copied
full publisher articles or a live news feed. No publisher photos or externally hosted scripts are
reproduced. General educational statements do not replace individual medical advice.

A source check is recorded as 2026-12-07. It is not a publication date, clinical review, automatic
freshness guarantee or claim that a publisher endorsed HealthLens. The first version intentionally
uses a small auditable catalogue rather than scraping third-party content. Live news ingestion,
content licensing and article-management UI are separate work.

## Install

Stop backend/frontend with Control+C, save files and create a branch from your working US7
branch (or updated main if US7 is merged):

```sh
cd ~/Documents/HealthLens
git status
git switch -c feature/health-articles
```

Save/commit unfinished US7 work before changing branches. Extract the ZIP outside the repository.
Copy INDIVIDUAL files into matching destinations inside the existing HealthLens project:

| Update file | Destination | Action |
| --- | --- | --- |
| backend/app/main.py | backend/app/main.py | Replace whole file and save. |
| backend/app/article_catalog.py | backend/app/article_catalog.py | Add. |
| backend/tests/test_articles.py | backend/tests/test_articles.py | Add. |
| frontend/src/main.jsx | frontend/src/main.jsx | Replace whole file and save. |
| frontend/src/Articles.jsx | frontend/src/Articles.jsx | Add. |
| frontend/src/articles.css | frontend/src/articles.css | Add. |
| USER_STORY_8.md | USER_STORY_8.md | Add. |

Keep all other source files (especially backend/app/dietary.py and the earlier frontend modules),
existing tests, requirements, package manifests and configuration. Do not replace directories or
create a new nested app folder. Both new catalogue and replacement backend main.py must be copied.
No new Python or JavaScript dependency is needed beyond US7.

## Tests and run

```sh
cd ~/Documents/HealthLens/backend
source .venv/bin/activate
python -m pytest -q
uvicorn app.main:app --reload --port 8001
```

Expected: 127 passed if every earlier test file is still present.
Keep using the SAME existing PostgreSQL container/database. A health_articles table is created
on startup and the four missing catalogue entries are seeded. Existing account tables are unchanged.
Do not remove database volumes or switch to a new empty database.

In a second terminal:

```sh
cd ~/Documents/HealthLens/frontend
npm run dev
```

Open http://localhost:5173/login, sign in and click Health Articles.
Direct URL: http://localhost:5173/articles.
Ollama, SMTP and live internet requests are NOT needed for in-app article browsing.
Original-source links need internet and open only when the user clicks them.

## Manual acceptance checks

| Check | Expected |
| --- | --- |
| Open Health Articles | Four initial summaries with categories. |
| Select Nutrition | Only Nutrition items shown. |
| Select All articles | All available items return. |
| Read article | In-app content, source attribution and original-source link. |
| Back to article list | Returns to category/search context. |
| Search unmatched text | Clear no-match state and view-all option. |
| Open /articles?article=not-found | Unavailable message and list view. |
| Sign out and reopen articles | Redirect to login. |
| Use other authenticated account | Same public educational catalogue; no private account data in content. |

Empty-category behavior is automated by marking the only article in a category unavailable in an
isolated test database. All four categories initially contain an item. Do not delete live data
just to demonstrate the empty state. Pagination has six items per page, so the initial catalogue
fits one page; the pagination test supplies additional temporary entries.

## Database/content behavior

health_articles stores slug, title, category, summary, paragraph list, source name/URL,
source_checked_on and is_available. Slug is its primary key.

At startup only MISSING seed slugs are inserted. Seeding is idempotent and does not overwrite
edited titles/body or republish an article marked is_available=false. Multi-worker seed races
are handled with nested transactions and the unique slug key. Hard-deleting a seed row causes
it to be reinserted at next startup; use the availability flag for withdrawals.

There is no public create/update/delete endpoint or admin article editor in US8. Content must
be managed by the team with appropriate database access until a separate management feature exists.
Changing article_catalog.py alone does not overwrite an already-seeded article; use a reviewed
migration/editor for published content updates. Avoid deleting the table or reseeding real data.

Articles are shared educational content, but API reads still require authentication as the use
case specifies. No user health data is sent to publishers or external AI services for browsing.
Paragraphs are rendered as text in React, not raw publisher HTML. Private session tokens are never
included in URLs or article payloads. API responses use no-store, as with earlier account routes.

## API

GET /api/articles?category=all&q=keyword&page=1

- Valid category values: all, nutrition, fitness, sleep, mental_health.
- Only is_available=true records are listed.
- Search is optional, case-insensitive and capped at 100 characters.
- Percent/underscore search characters are treated literally, not SQL wildcards.
- Returns metadata, total count, current page and six-item page size.

GET /api/articles/{slug}

- Returns available article content and source URL, or 404 with the unavailable message.
- Unauthenticated sessions return 401; suspended/locked accounts return 403.

## Source references

- HealthHub: Plan Your Meals with My Healthy Plate
  https://www.healthhub.sg/well-being-and-lifestyle/food-diet-and-nutrition/plan-your-meals-with-my-healthy-plate
- WHO: Physical activity
  https://www.who.int/news-room/fact-sheets/detail/physical-activity
- NHS: Self-help tips to fight tiredness
  https://www.nhs.uk/live-well/sleep-and-tiredness/self-help-tips-to-fight-fatigue/
- WHO: Stress
  https://www.who.int/news-room/questions-and-answers/item/stress

## Verification performed

- 127 backend tests passed: existing 108 plus 19 article cases.
- Tests cover list metadata, all category filters, article detail/attribution, empty categories,
  missing/withdrawn articles, idempotent seeds, no accidental republication, literal/case-insensitive
  search, pagination, invalid filters and unauthenticated/expired/suspended access.
- Tests use isolated SQLite with mocked AI/email, never the live account database.
- React production build passed with Vite 6.4.6/native config loader.
- Existing lazy-loaded Plotly chunk size warning remains non-fatal.
- Manual browser checks and live PostgreSQL upgrade were not performed here.

## Save to GitHub

From the repository root after local testing:

```sh
git add backend/app/main.py backend/app/article_catalog.py backend/tests/test_articles.py frontend/src/main.jsx frontend/src/Articles.jsx frontend/src/articles.css USER_STORY_8.md
git diff --cached --stat
git commit -m "Implement User Story 8: Browse health articles by category"
git push -u origin feature/health-articles
```

Expect only these seven source/test/guide files, not .venv, node_modules or .env.
Use feature/dietary-recommendations as PR base if US7 is unmerged; otherwise use main.
