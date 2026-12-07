import os
import time

os.environ["DATABASE_URL"] = "sqlite://"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app import main


@pytest.fixture
def client(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    monkeypatch.setattr(main, "engine", engine)
    async def fake_questions(goals):
        return [{"id": "q1", "text": "What makes a regular routine difficult for you?"}]
    monkeypatch.setattr(main, "generate_questions", fake_questions)
    with TestClient(main.app, headers={"origin": main.APP_ORIGIN}) as c:
        yield c
    engine.dispose()


def payload(client, email="bryan@example.com"):
    result = client.post("/api/registration/questions", json={"goals": ["weight_loss"]})
    assert result.status_code == 200
    return {
        "email": email, "password": "correct horse battery", "confirm_password": "correct horse battery",
        "profile": {"age": 24, "gender": "male", "height_cm": 170, "weight_kg": 80,
                    "target_area": "Improve routine", "time_available_minutes": 30,
                    "diet": "No restriction", "allergies": "None", "blood_pressure": "unknown",
                    "stress_level": 5, "home_equipment": "None", "injuries_or_ailments": "None",
                    "preference_balance": 50, "goals": ["weight_loss"]},
        "quiz_id": result.json()["quiz_id"], "answers": {"q1": "Limited time"},
        "privacy_consent": True, "safety_acknowledged": True,
    }


def test_creates_account_hashes_password_and_logs_in(client):
    body = payload(client)
    response = client.post("/api/auth/register", json=body)
    assert response.status_code == 201
    assert response.json()["redirect_to"] == "/dashboard"
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=lax" in response.headers["set-cookie"]
    assert "password" not in response.text
    assert client.get("/api/auth/me").json()["email"] == body["email"]
    with Session(main.engine) as db:
        user = db.scalar(select(main.User))
        assert user.password_hash != body["password"]
        assert main.password_hasher.verify(body["password"], user.password_hash)
        assert user.profile["follow_up_answers"] == body["answers"]
        assert user.policy_version == main.POLICY_VERSION
        assert db.get(main.Quiz, body["quiz_id"]) is None


def test_duplicate_email_is_case_insensitive(client):
    assert client.post("/api/auth/register", json=payload(client)).status_code == 201
    response = client.post("/api/auth/register", json=payload(client, "BRYAN@example.com"))
    assert response.status_code == 409
    assert response.json()["detail"] == "Email already in use"


@pytest.mark.parametrize("field,value", [("privacy_consent", False), ("safety_acknowledged", False),
    ("confirm_password", "different password"), ("email", "invalid"), ("password", "short"),
    ("answers", {}), ("answers", {"q1": "   "}), ("answers", {"q1": "ok", "q2": "extra"})])
def test_invalid_registration_is_atomic(client, field, value):
    body = payload(client)
    body[field] = value
    response = client.post("/api/auth/register", json=body)
    assert response.status_code == 422
    assert "correct horse battery" not in response.text
    with Session(main.engine) as db:
        assert db.scalar(select(main.User)) is None
        assert db.scalar(select(main.LoginSession)) is None


def test_changed_goals_and_expired_quiz(client):
    body = payload(client)
    body["profile"]["goals"] = ["sleep_quality"]
    assert client.post("/api/auth/register", json=body).status_code == 422
    body["profile"]["goals"] = ["weight_loss"]
    with Session(main.engine) as db:
        quiz = db.get(main.Quiz, body["quiz_id"])
        quiz.expires_at = time.time() - 1
        db.commit()
    assert client.post("/api/auth/register", json=body).status_code == 422


def test_session_missing_expired_and_quiz_reuse(client):
    assert client.get("/api/auth/me").status_code == 401
    body = payload(client)
    assert client.post("/api/auth/register", json=body).status_code == 201
    body["email"] = "another@example.com"
    assert client.post("/api/auth/register", json=body).status_code == 422
    with Session(main.engine) as db:
        session = db.scalar(select(main.LoginSession))
        session.expires_at = time.time() - 1
        db.commit()
    assert client.get("/api/auth/me").status_code == 401


def test_rejects_untrusted_origin(client):
    response = client.post("/api/registration/questions", json={"goals": ["weight_loss"]}, headers={"origin": "https://untrusted.example"})
    assert response.status_code == 403


def test_ai_unavailable_does_not_create_account(client, monkeypatch):
    async def unavailable(goals):
        raise main.HTTPException(503, "Questions unavailable")
    monkeypatch.setattr(main, "generate_questions", unavailable)
    assert client.post("/api/registration/questions", json={"goals": ["weight_loss"]}).status_code == 503
    with Session(main.engine) as db:
        assert db.scalar(select(main.User)) is None


def test_model_output_validation():
    with pytest.raises(ValueError):
        main.GeneratedQuiz.model_validate({"questions": [{"id": "q1", "text": "Question one?"}, {"id": "q1", "text": "Question two?"}]})
