# User Story 9 — Sleep & Stress Management

This overlay adds the authenticated `/wellbeing` page, with separate Sleep and Stress Management choices. Ollama selects and ranks two or three source-based lifestyle tips using a small structured profile and recent real progress logs. Each tip includes its source and a deterministic context note. This is general lifestyle support, not a medical diagnosis or treatment. AI selects existing tips rather than writing unrestricted medical advice.

## Install into your existing HealthLens repository

Start from your working User Story 8 code. Stop the backend and frontend with Control+C. Create a branch from that version:

```sh
cd ~/Documents/HealthLens
git switch -c feature/sleep-stress-advice
```

Copy the files from this package into the matching locations directly inside HealthLens. Replace the WHOLE contents of the two existing main files; add the other files. Do not create a nested healthlens-wellbeing-update directory in the repository.

- Replace `backend/app/main.py`
- Add `backend/app/wellbeing.py`
- Add `backend/tests/test_wellbeing.py`
- Replace `frontend/src/main.jsx`
- Add `frontend/src/Wellbeing.jsx`
- Add `frontend/src/wellbeing.css`
- Add `USER_STORY_9.md`

Keep all existing files from User Stories 1–8, including dietary.py, article_catalog.py, frontend feature components, requirements and package files. No additional dependencies are introduced.

## Run locally

Open Ollama and make sure the model is downloaded:

```sh
ollama pull llama3.2:3b
```

Backend terminal:

```sh
cd ~/Documents/HealthLens/backend
source .venv/bin/activate
export OLLAMA_MODEL=llama3.2:3b
export OLLAMA_URL=http://localhost:11434
uvicorn app.main:app --reload --port 8001
```

Keep your existing database environment settings and PostgreSQL container running. Startup creates the two new advice/cooldown tables without deleting existing data.

Frontend terminal:

```sh
cd ~/Documents/HealthLens/frontend
npm run dev
```

Open your frontend (normally http://localhost:5173), sign in, and select **Sleep & Stress**. Select a category, review the input preview, and generate advice. A cold model may take up to three minutes. You can regenerate after the short cooldown. Saved advice survives reloads and is shown separately for each category and user.

## Input requirements and privacy

An adult age and health goals are required. Sleep additionally needs a sleep-quality goal or real sleep logs from the past seven calendar days. Stress needs a valid profile stress level or real recent stress logs. Dates use Asia/Singapore. Demo logs are excluded.

The current profile editor does not expose all health metrics; use a suitable existing registration profile or real analytics logs. The exact incomplete-profile message is: “Please update your health profile to receive personalized advice”.

Only the displayed structured input is sent to your configured Ollama server. Email, name, password, free-text onboarding answers, conditions and allergies are excluded. Keep Ollama local if you want inference on your computer. Advice and input snapshots are stored in your application database. Context notes are deterministic, not SHAP explanations.

## Validation

Run the cumulative backend suite and frontend build:

```sh
cd ~/Documents/HealthLens/backend
python -m pytest -q
cd ../frontend
npm run build
```

New tests cover both categories, saving/loading, user isolation, missing data, authentication, invalid model responses, model failures, cooldowns, input privacy, and session/profile changes during generation. Automated tests mock inference; they do not validate live model quality, browser interactions, or PostgreSQL deployment.

Manually check both categories with local Ollama running. Reload to check saved advice. With Ollama unavailable, generation must show “Unable to generate recommendations. Please try again later.” without saving a new result; older saved advice remains labelled with its earlier timestamp. There is no silent fallback. Per-user/category reservations cover a model request with a 15-second cooldown after completion. Production also needs a gateway rate limit.

## Sources

- NHS sleep: https://www.nhs.uk/every-mind-matters/mental-health-issues/sleep/
- WHO stress: https://www.who.int/news-room/questions-and-answers/item/stress
- NHS breathing: https://www.nhs.uk/mental-health/self-help/guides-tools-and-activities/breathing-exercises-for-stress/

Feedback on recommendations is reserved for User Story 10.
