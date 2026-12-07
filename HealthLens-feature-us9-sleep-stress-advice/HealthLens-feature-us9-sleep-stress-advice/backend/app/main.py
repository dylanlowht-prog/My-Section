from .wellbeing import choose_tips, recommendations as wellbeing_tips, VERSION as WELLBEING_VERSION
from .article_catalog import ARTICLES, CATEGORIES, SOURCE_CHECKED_ON
from .dietary import build_plan, filter_plan, CATALOG_VERSION

import hashlib
import io
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import warnings
import json
import os
import secrets
import smtplib
import logging
import ssl
from email.message import EmailMessage
import time
from contextlib import asynccontextmanager
from typing import Literal
from uuid import uuid4

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, Response, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator, model_validator
from pwdlib import PasswordHash
from PIL import Image, ImageOps, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool
from sqlalchemy import Boolean, or_, func, Date, UniqueConstraint, LargeBinary, JSON, Float, Integer, String, create_engine, select, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

# PostgreSQL is the application database. SQLite is used only by isolated tests.
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg://healthlens:healthlens@localhost:5432/healthlens")
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
password_hasher = PasswordHash.recommended()
APP_ORIGIN = os.getenv("APP_ORIGIN", "http://localhost:5173")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
POLICY_VERSION = "registration-v1"
Goal = Literal["weight_loss", "sleep_quality", "general_health"]


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    profile: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[float] = mapped_column(Float)
    consent_at: Mapped[float] = mapped_column(Float)
    policy_version: Mapped[str] = mapped_column(String(60))


class Quiz(Base):
    __tablename__ = "registration_quizzes"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    goals: Mapped[list] = mapped_column(JSON)
    questions: Mapped[list] = mapped_column(JSON)
    expires_at: Mapped[float] = mapped_column(Float)


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    expires_at: Mapped[float] = mapped_column(Float)


class AccountAccess(Base):
    # Separate table avoids altering the existing US1 users table.
    __tablename__ = "account_access"
    user_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    role: Mapped[str] = mapped_column(String(20), default="user")
    status: Mapped[str] = mapped_column(String(20), default="active")
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[float] = mapped_column(Float, default=0)


class PasswordReset(Base):
    __tablename__ = "password_resets"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    expires_at: Mapped[float] = mapped_column(Float)


class ProfileAvatar(Base):
    __tablename__ = "profile_avatars"
    user_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    image: Mapped[bytes] = mapped_column(LargeBinary)
    updated_at: Mapped[float] = mapped_column(Float)


class ProgressLog(Base):
    __tablename__ = "progress_logs"
    __table_args__ = (UniqueConstraint("user_id", "logged_on", name="uq_progress_user_day"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    logged_on: Mapped[date] = mapped_column(Date, index=True)
    weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    sleep_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    steps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    active_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stress_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="user")


class MealSchedule(Base):
    __tablename__ = "meal_schedules"
    __table_args__ = (UniqueConstraint("user_id", "week_start", name="uq_meal_user_week"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    week_start: Mapped[date] = mapped_column(Date)
    profile_signature: Mapped[str] = mapped_column(String(64))
    plan: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[float] = mapped_column(Float)


class HealthArticle(Base):
    __tablename__ = "health_articles"
    slug: Mapped[str] = mapped_column(String(100), primary_key=True)
    title: Mapped[str] = mapped_column(String(250))
    category: Mapped[str] = mapped_column(String(30), index=True)
    summary: Mapped[str] = mapped_column(String(500))
    paragraphs: Mapped[list] = mapped_column(JSON)
    source_name: Mapped[str] = mapped_column(String(200))
    source_url: Mapped[str] = mapped_column(String(1000))
    source_checked_on: Mapped[date] = mapped_column(Date)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)


def seed_health_articles():
    # Seed only missing catalogue rows; never overwrite an editor's changes or
    # republish an article intentionally marked unavailable.
    with Session(engine) as db:
        for item in ARTICLES:
            if db.get(HealthArticle, item["slug"]):
                continue
            try:
                with db.begin_nested():
                    db.add(HealthArticle(**item, source_checked_on=date.fromisoformat(SOURCE_CHECKED_ON), is_available=True))
                    db.flush()
            except IntegrityError:
                pass  # Another worker may already have inserted this catalogue row.
        db.commit()


class WellbeingAdvice(Base):
    __tablename__ = "wellbeing_advice"
    id: Mapped[str] = mapped_column(String(36),primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36),index=True)
    category: Mapped[str] = mapped_column(String(10),index=True)
    generated_at: Mapped[float] = mapped_column(Float)
    context: Mapped[dict] = mapped_column(JSON)
    tips: Mapped[list] = mapped_column(JSON)
    model_name: Mapped[str] = mapped_column(String(200))
    catalogue_version: Mapped[str] = mapped_column(String(60))


class WellbeingAttempt(Base):
    __tablename__ = "wellbeing_attempts"
    key: Mapped[str] = mapped_column(String(60),primary_key=True)
    next_allowed: Mapped[float] = mapped_column(Float)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class GoalRequest(StrictModel):
    goals: list[Goal] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def distinct_goals(self):
        if len(set(self.goals)) != len(self.goals):
            raise ValueError("Select each goal only once")
        return self


class Question(StrictModel):
    id: str = Field(pattern=r"^q[1-5]$")
    text: str = Field(min_length=5, max_length=240)


class GeneratedQuiz(StrictModel):
    questions: list[Question] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def distinct_questions(self):
        if len({q.id for q in self.questions}) != len(self.questions):
            raise ValueError("Duplicate question IDs")
        return self


class HealthProfile(GoalRequest):
    age: int = Field(ge=18, le=120)
    gender: Literal["female", "male", "other", "prefer_not_to_say"]
    height_cm: float = Field(gt=0, le=300, allow_inf_nan=False)
    weight_kg: float = Field(gt=0, le=700, allow_inf_nan=False)
    target_area: str = Field(min_length=1, max_length=500)
    time_available_minutes: int = Field(ge=0, le=1440)
    diet: str = Field(min_length=1, max_length=1000)
    allergies: str = Field(min_length=1, max_length=1000)
    blood_pressure: str = Field(min_length=1, max_length=100)  # Allows "unknown".
    stress_level: int = Field(ge=1, le=10)
    home_equipment: str = Field(min_length=1, max_length=1000)
    injuries_or_ailments: str = Field(min_length=1, max_length=1000)
    preference_balance: int = Field(ge=0, le=100)


class Registration(StrictModel):
    email: EmailStr
    # SecretStr prevents inadvertent password disclosure in object representations.
    password: SecretStr
    confirm_password: SecretStr
    profile: HealthProfile
    quiz_id: str = Field(min_length=20, max_length=64)
    answers: dict[str, str]
    privacy_consent: bool
    safety_acknowledged: bool

    @model_validator(mode="after")
    def validate_credentials(self):
        password = self.password.get_secret_value()
        if not 12 <= len(password) <= 128:
            raise ValueError("Password must contain 12–128 characters")
        if password != self.confirm_password.get_secret_value():
            raise ValueError("Passwords do not match")
        if not self.privacy_consent:
            raise ValueError("You must agree to the privacy policy to create an account")
        if not self.safety_acknowledged:
            raise ValueError("Please acknowledge the safety disclaimer")
        if len(self.answers) > 5 or any(not isinstance(v, str) or not v.strip() or len(v) > 2000 for v in self.answers.values()):
            raise ValueError("Answer each follow-up question using 1–2000 characters")
        return self


def get_db():
    with Session(engine) as db:
        yield db


@asynccontextmanager
async def lifespan(app):
    # For this standalone feature; use schema migrations in the integrated project.
    Base.metadata.create_all(engine)
    seed_health_articles()
    yield


app = FastAPI(title="HealthLens Accounts", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # FastAPI defaults include submitted inputs. Never echo credentials/health data.
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": list(error["loc"]), "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]})


@app.middleware("http")
async def browser_security(request: Request, call_next):
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        # Browser writes require the known frontend origin, including cookie actions.
        if request.headers.get("origin") != APP_ORIGIN:
            return JSONResponse(status_code=403, content={"detail": "Untrusted request origin"})
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


async def generate_questions(goals: list[str]) -> list[dict]:
    # Only goal labels go to the self-hosted model; no email, password or health history.
    try:
        # A cold local 8B model can take several minutes to load and generate.
        async with httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=5.0)) as client:
            response = await client.post(os.getenv("OLLAMA_URL", "http://localhost:11434") + "/api/chat", json={
                "model": os.getenv("OLLAMA_MODEL", "llama3.2:3b"),
                "messages": [{"role": "system", "content":
                    "Create 1 to 5 short lifestyle onboarding questions tailored to the selected goals. "
                    "Use IDs q1 to q5. Ask about routines, preferences and barriers. "
                    "Do not provide advice, diagnoses or request identifying details. Return JSON only."},
                    {"role": "user", "content": json.dumps({"selected_goals": goals})}],
                "format": GeneratedQuiz.model_json_schema(), "stream": False,
                "options": {"temperature": 0.2, "num_predict": 512, "num_ctx": 2048}
            })
            response.raise_for_status()
            quiz = GeneratedQuiz.model_validate_json(response.json()["message"]["content"])
            return [q.model_dump() for q in quiz.questions]
    except httpx.TimeoutException:
        raise HTTPException(503, "The AI took too long to respond. Please retry after the model has loaded; your account has not been created.")
    except httpx.ConnectError:
        raise HTTPException(503, "Cannot connect to Ollama. Open the Ollama app and retry; your account has not been created.")
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise HTTPException(503, "Follow-up questions are unavailable. Please retry; your account has not been created.")


@app.post("/api/registration/questions")
async def questions(payload: GoalRequest, db: Session = Depends(get_db)):
    generated = await generate_questions(payload.goals)
    quiz = Quiz(id=secrets.token_urlsafe(32), goals=sorted(payload.goals), questions=generated, expires_at=time.time() + 3600)
    db.add(quiz)
    db.commit()
    return {"quiz_id": quiz.id, "questions": generated, "expires_in_seconds": 3600}


@app.post("/api/auth/register", status_code=201)
def register(payload: Registration, response: Response, db: Session = Depends(get_db)):
    email = str(payload.email).lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Email already in use")
    # Lock each quiz while consuming it so concurrent registrations cannot reuse it.
    quiz = db.scalar(select(Quiz).where(Quiz.id == payload.quiz_id).with_for_update())
    if not quiz or quiz.expires_at <= time.time():
        raise HTTPException(422, "Follow-up questions expired. Generate them again.")
    if quiz.goals != sorted(payload.profile.goals):
        raise HTTPException(422, "Goals changed. Generate new follow-up questions.")
    if set(payload.answers) != {q["id"] for q in quiz.questions}:
        raise HTTPException(422, "Answer every follow-up question")
    now = time.time()
    user = User(id=str(uuid4()), email=email,
        password_hash=password_hasher.hash(payload.password.get_secret_value()),
        profile={**payload.profile.model_dump(), "follow_up_questions": quiz.questions,
                 "follow_up_answers": {k: v.strip() for k, v in payload.answers.items()},
                 "safety_acknowledged": True},
        created_at=now, consent_at=now, policy_version=POLICY_VERSION)
    token = secrets.token_urlsafe(32)
    db.add(user)
    db.add(AccountAccess(user_id=user.id, role="user", status="active", failed_attempts=0, locked_until=0))
    db.add(LoginSession(token_hash=hashlib.sha256(token.encode()).hexdigest(), user_id=user.id, expires_at=now + 86400))
    db.delete(quiz)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already in use")
    response.set_cookie("healthlens_session", token, httponly=True, secure=COOKIE_SECURE, samesite="lax", max_age=86400, path="/")
    return {"id": user.id, "email": user.email, "redirect_to": "/dashboard"}


# Login security state is stored server-side and is never accepted from the browser.
DUMMY_PASSWORD_HASH = password_hasher.hash(secrets.token_urlsafe(32))
SESSION_SECONDS = 86400
REMEMBER_SECONDS = 30 * 86400


class LoginInput(StrictModel):
    email: EmailStr
    password: SecretStr
    remember_me: bool = False

    @model_validator(mode="after")
    def bounded_password(self):
        if not 1 <= len(self.password.get_secret_value()) <= 128:
            raise ValueError("Password must contain 1–128 characters")
        return self


class ForgotInput(StrictModel):
    email: EmailStr


class ResetInput(StrictModel):
    token: str = Field(min_length=20, max_length=128)
    password: SecretStr
    confirm_password: SecretStr

    @model_validator(mode="after")
    def matching_passwords(self):
        if not 12 <= len(self.password.get_secret_value()) <= 128:
            raise ValueError("Password must contain 12–128 characters")
        if self.password.get_secret_value() != self.confirm_password.get_secret_value():
            raise ValueError("Passwords do not match")
        return self


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def access_for(db, user):
    access = db.get(AccountAccess, user.id)
    if access is None:
        # Existing US1 accounts are ordinary active users, never admins.
        access = AccountAccess(user_id=user.id, role="user", status="active", failed_attempts=0, locked_until=0)
        db.add(access)
        db.flush()
    return access


def blocked(access):
    return access.status != "active" or access.locked_until > time.time()


def current_user(request: Request, db: Session = Depends(get_db)):
    session = db.get(LoginSession, digest(request.cookies.get("healthlens_session", "")))
    if not session or session.expires_at <= time.time():
        raise HTTPException(401, "Please sign in")
    user = db.get(User, session.user_id)
    if not user:
        raise HTTPException(401, "Please sign in")
    # Check account status on every protected request, including older sessions.
    access = access_for(db, user)
    db.commit()
    if blocked(access):
        raise HTTPException(403, "Your account has been suspended or locked. Please contact support.")
    return user


@app.post("/api/auth/login")
def login(payload: LoginInput, request: Request, response: Response, db: Session = Depends(get_db)):
    # Serialise attempts for each existing account; safe across PostgreSQL workers.
    user = db.scalar(select(User).where(User.email == str(payload.email).lower()).with_for_update())
    valid = password_hasher.verify(payload.password.get_secret_value(), user.password_hash if user else DUMMY_PASSWORD_HASH)
    if not user:
        raise HTTPException(401, "Invalid email or password")
    access = access_for(db, user)
    if blocked(access):
        db.commit()
        # Do not disclose account status unless the password was correct.
        if valid:
            raise HTTPException(403, "Your account has been suspended or locked. Please contact support.")
        raise HTTPException(401, "Invalid email or password")
    if access.locked_until and access.locked_until <= time.time():
        access.failed_attempts = 0
        access.locked_until = 0
    if not valid:
        access.failed_attempts += 1
        if access.failed_attempts >= 5:
            access.locked_until = time.time() + 900
        db.commit()
        raise HTTPException(401, "Invalid email or password")
    access.failed_attempts = 0
    access.locked_until = 0
    # Replace the current browser session rather than retaining a fixed token.
    db.execute(delete(LoginSession).where(LoginSession.token_hash == digest(request.cookies.get("healthlens_session", ""))))
    token = secrets.token_urlsafe(32)
    lifetime = REMEMBER_SECONDS if payload.remember_me else SESSION_SECONDS
    db.add(LoginSession(token_hash=digest(token), user_id=user.id, expires_at=time.time() + lifetime))
    db.commit()
    response.set_cookie("healthlens_session", token, httponly=True, secure=COOKIE_SECURE,
                        samesite="lax", max_age=lifetime if payload.remember_me else None, path="/")
    return {"email": user.email, "role": access.role,
            "redirect_to": "/admin" if access.role == "admin" else "/dashboard"}


@app.get("/api/auth/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    access = access_for(db, user)
    db.commit()
    return {"id": user.id, "email": user.email, "goals": user.profile.get("goals", []), "role": access.role}


@app.get("/api/admin/overview")
def admin_overview(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if access_for(db, user).role != "admin":
        raise HTTPException(403, "Administrator access required")
    return {"message": "Admin authentication is working. Admin management modules are not connected yet."}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token_hash = digest(request.cookies.get("healthlens_session", ""))
    session = db.get(LoginSession, token_hash)
    expired = session is None or session.expires_at <= time.time()
    # Idempotent: expired/missing sessions need no invalidation and are not errors.
    if not expired:
        db.delete(session)
        db.commit()
    response.delete_cookie("healthlens_session", path="/", secure=COOKIE_SECURE, httponly=True, samesite="lax")
    return {"message": "You have been successfully logged out.", "session_expired": expired}



def send_reset_email(address, token):
    # Never print tokens or emails to logs. The reset URL is built from trusted config.
    message = EmailMessage()
    message["Subject"] = "Reset your HealthLens password"
    message["From"] = os.getenv("SMTP_FROM", "healthlens@localhost")
    message["To"] = address
    message.set_content("Open this link within 30 minutes to reset your HealthLens password:\n\n"
                        + APP_ORIGIN + "/reset-password#token=" + token
                        + "\n\nIf you did not request this, ignore this email.")
    try:
        with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587")), timeout=15) as smtp:
            if os.getenv("SMTP_STARTTLS", "true").lower() == "true":
                smtp.starttls(context=ssl.create_default_context())
            if os.getenv("SMTP_USER"):
                smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
            smtp.send_message(message)
    except Exception:
        logging.getLogger(__name__).error("Password reset email delivery failed; check SMTP service configuration.")


@app.post("/api/auth/forgot-password", status_code=202)
def forgot_password(payload: ForgotInput, background: BackgroundTasks, db: Session = Depends(get_db)):
    if not os.getenv("SMTP_HOST"):
        raise HTTPException(503, "Password reset email is not configured. Please contact the project team.")
    user = db.scalar(select(User).where(User.email == str(payload.email).lower()).with_for_update())
    if user:
        # Limit email requests to once a minute and invalidate previous links.
        recent = db.scalar(select(PasswordReset).where(PasswordReset.user_id == user.id, PasswordReset.expires_at > time.time() + 1740))
        if not recent:
            db.execute(delete(PasswordReset).where(PasswordReset.user_id == user.id))
            token = secrets.token_urlsafe(32)
            db.add(PasswordReset(token_hash=digest(token), user_id=user.id, expires_at=time.time() + 1800))
            db.commit()
            background.add_task(send_reset_email, user.email, token)
    return {"message": "If an account exists for that email, a reset link will be sent. Check your inbox and spam folder."}


@app.post("/api/auth/reset-password")
def reset_password(payload: ResetInput, db: Session = Depends(get_db)):
    # Lock user first, as in forgot/login; consistent lock ordering avoids deadlocks.
    candidate = db.get(PasswordReset, digest(payload.token))
    if not candidate:
        raise HTTPException(400, "Reset link is invalid or expired")
    user = db.scalar(select(User).where(User.id == candidate.user_id).with_for_update())
    reset = db.scalar(select(PasswordReset).where(PasswordReset.token_hash == digest(payload.token)).execution_options(populate_existing=True))
    if not user or not reset or reset.expires_at <= time.time():
        raise HTTPException(400, "Reset link is invalid or expired")
    user.password_hash = password_hasher.hash(payload.password.get_secret_value())
    db.execute(delete(PasswordReset).where(PasswordReset.user_id == user.id))
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    access = access_for(db, user)
    access.failed_attempts = 0
    access.locked_until = 0  # Never remove an administrator-imposed status restriction.
    db.commit()
    return {"message": "Password updated. Please sign in with your new password."}


# Profile reads always resolve identity from the session, never a submitted user ID.
@app.get("/api/profile")
def view_profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    access = access_for(db, user)
    health_fields = ("age", "gender", "height_cm", "weight_kg", "target_area",
                     "time_available_minutes", "diet", "allergies", "blood_pressure",
                     "stress_level", "home_equipment", "injuries_or_ailments",
                     "goals", "preference_balance", "follow_up_questions", "follow_up_answers")
    return {
        "account": {"email": user.email, "name": user.profile.get("name"),
                    "phone": user.profile.get("phone"), "address": user.profile.get("address"), "role": access.role, "status": access.status,
                    "created_at": user.created_at, "consent_at": user.consent_at,
                    "policy_version": user.policy_version},
        "health": {key: user.profile.get(key) for key in health_fields},
        "has_avatar": db.get(ProfileAvatar, user.id) is not None,
    }


def normalized_avatar(data: bytes, declared_type: str) -> bytes:
    # Decode the file rather than trusting its name or Content-Type. Re-encode to
    # discard metadata and embedded non-image content. SVG/GIF are not accepted.
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                expected = {"image/png": "PNG", "image/jpeg": "JPEG"}[declared_type]
                if image.format != expected:
                    raise ValueError("File contents do not match its image type")
                if image.width > 4096 or image.height > 4096 or image.width * image.height > 16_000_000:
                    raise ValueError("Image dimensions must be at most 4096 pixels per side and 16 megapixels")
                image.load()
                image = ImageOps.exif_transpose(image)
                image.thumbnail((1024, 1024))
                rgba = image.convert("RGBA")
                background = Image.new("RGB", rgba.size, "white")
                background.paste(rgba, mask=rgba.getchannel("A"))
                output = io.BytesIO()
                background.save(output, format="JPEG", quality=85)
                return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombWarning, Image.DecompressionBombError):
        raise HTTPException(422, "Upload a valid PNG or JPEG, at most 4096 pixels per side and 16 megapixels")


@app.put("/api/profile/avatar")
async def upload_avatar(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    declared_type = request.headers.get("content-type", "").split(";")[0].lower()
    if declared_type not in {"image/png", "image/jpeg"}:
        raise HTTPException(415, "Only PNG and JPEG profile pictures are supported")
    chunks = bytearray()
    async for chunk in request.stream():
        chunks.extend(chunk)
        if len(chunks) > 2 * 1024 * 1024:
            raise HTTPException(413, "Profile picture must be 2 MB or smaller")
    if not chunks:
        raise HTTPException(422, "Choose an image to upload")
    image = await run_in_threadpool(normalized_avatar, bytes(chunks), declared_type)
    # Lock the owning user to serialize two concurrent first-avatar uploads.
    db.scalar(select(User).where(User.id == user.id).with_for_update())
    avatar = db.get(ProfileAvatar, user.id)
    if avatar:
        avatar.image = image
        avatar.updated_at = time.time()
    else:
        db.add(ProfileAvatar(user_id=user.id, image=image, updated_at=time.time()))
    db.commit()
    return {"message": "Profile picture updated", "has_avatar": True}


@app.get("/api/profile/avatar")
def view_avatar(user: User = Depends(current_user), db: Session = Depends(get_db)):
    avatar = db.get(ProfileAvatar, user.id)
    if not avatar:
        raise HTTPException(404, "No profile picture uploaded")
    return Response(avatar.image, media_type="image/jpeg", headers={
        "Content-Disposition": 'inline; filename="profile.jpg"', "Cache-Control": "no-store"})


class EditPersonalDetails(StrictModel):
    name: str = Field(max_length=100)
    phone: str = Field(max_length=30)
    address: str = Field(max_length=500)
    current_password: SecretStr

    @field_validator("phone")
    @classmethod
    def phone_format(cls, value):
        if value and (not re.fullmatch(r"[+0-9() .-]+", value) or not 7 <= len(re.sub(r"\D", "", value)) <= 20):
            raise ValueError("Enter a valid phone number with 7–20 digits, or leave it blank")
        return value

    @field_validator("name", "phone", "address")
    @classmethod
    def no_controls(cls, value):
        if any(ord(c) < 32 and c not in "\n\r" for c in value):
            raise ValueError("Personal details contain unsupported control characters")
        return value

    @model_validator(mode="after")
    def password_size(self):
        if not 1 <= len(self.current_password.get_secret_value()) <= 128:
            raise ValueError("Enter your current password")
        return self


class ChangePassword(StrictModel):
    current_password: SecretStr
    new_password: SecretStr
    confirm_password: SecretStr

    @model_validator(mode="after")
    def valid_passwords(self):
        current = self.current_password.get_secret_value()
        new = self.new_password.get_secret_value()
        if not 1 <= len(current) <= 128:
            raise ValueError("Enter your current password")
        if not 12 <= len(new) <= 128:
            raise ValueError("New password must contain 12–128 characters")
        if new != self.confirm_password.get_secret_value():
            raise ValueError("Passwords do not match")
        if current == new:
            raise ValueError("Choose a new password different from your current password")
        return self


def reauthenticate(db: Session, user: User, password: SecretStr):
    # Lock/reload before verifying so a concurrent password/profile update cannot
    # cause old data or password hashes to be used for this sensitive operation.
    locked_user = db.scalar(select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True))
    access = access_for(db, locked_user)
    if blocked(access):
        raise HTTPException(403, "Your account has been suspended or locked. Please contact support.")
    if access.locked_until and access.locked_until <= time.time():
        access.failed_attempts = 0
        access.locked_until = 0
    if not password_hasher.verify(password.get_secret_value(), locked_user.password_hash):
        access.failed_attempts += 1
        if access.failed_attempts >= 5:
            access.locked_until = time.time() + 900
        db.commit()
        raise HTTPException(403, "Current password is incorrect. No changes were saved.")
    access.failed_attempts = 0
    access.locked_until = 0
    return locked_user


@app.put("/api/profile")
def edit_profile(payload: EditPersonalDetails, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user = reauthenticate(db, user, payload.current_password)
    # Replace the JSON value to ensure SQLAlchemy persists it. Preserve all health,
    # questionnaire, consent and other stored values outside these three fields.
    user.profile = {**user.profile, "name": payload.name or None,
                    "phone": payload.phone or None, "address": payload.address or None}
    db.commit()
    return {"message": "Profile updated successfully.", "profile": view_profile(user, db)}


@app.post("/api/auth/change-password")
def change_password(payload: ChangePassword, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user = reauthenticate(db, user, payload.current_password)
    user.password_hash = password_hasher.hash(payload.new_password.get_secret_value())
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    db.execute(delete(PasswordReset).where(PasswordReset.user_id == user.id))
    db.commit()
    response = JSONResponse({"message": "Password updated. Please sign in with your new password."})
    response.delete_cookie("healthlens_session", path="/", secure=COOKIE_SECURE, httponly=True, samesite="lax")
    return response


METRICS = {
    "weight_kg": {"label": "Weight", "unit": "kg"},
    "sleep_hours": {"label": "Sleep", "unit": "hours"},
    "steps": {"label": "Steps", "unit": "steps"},
    "active_minutes": {"label": "Activity", "unit": "minutes"},
    "stress_level": {"label": "Stress level", "unit": "1-10"},
}


def progress_range(start: date | None = None, end: date | None = None):
    today = datetime.now(ZoneInfo("Asia/Singapore")).date()
    end = end or today
    start = start or end - timedelta(days=29)
    if start > end:
        raise HTTPException(422, "Start date must be on or before end date")
    if end > today:
        raise HTTPException(422, "End date cannot be in the future")
    if (end - start).days > 365:
        raise HTTPException(422, "Choose a date range of at most 366 days")
    return start, end


def progress_data(db, user_id, start, end):
    records = db.scalars(select(ProgressLog).where(ProgressLog.user_id == user_id,
        ProgressLog.logged_on >= start, ProgressLog.logged_on <= end).order_by(ProgressLog.logged_on)).all()
    points = [{"date": row.logged_on.isoformat(), "source": row.source,
               **{key: getattr(row, key) for key in METRICS}} for row in records]
    summary = {}
    for key in METRICS:
        values = [point[key] for point in points if point[key] is not None]
        summary[key] = {"count": len(values), "first": values[0] if values else None,
            "latest": values[-1] if values else None,
            "average": round(sum(values) / len(values), 2) if values else None,
            "change": round(values[-1] - values[0], 2) if len(values) >= 2 else None}
    return {"start": start.isoformat(), "end": end.isoformat(), "timezone": "Asia/Singapore",
        "points": points, "summary": summary, "metrics": METRICS,
        "has_demo_data": any(point["source"] == "demo" for point in points),
        "empty_message": "No historical logs in this date range. Start logging your daily data to see your progress." if not points else None}


@app.get("/api/analytics/progress")
def view_progress(start: date | None = Query(default=None), end: date | None = Query(default=None),
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    start, end = progress_range(start, end)
    return progress_data(db, user.id, start, end)


def progress_pdf(data):
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
    from reportlab.graphics.shapes import Drawing, Line, Circle, String
    stream = io.BytesIO()
    styles = getSampleStyleSheet()
    story = [Paragraph("HealthLens | Progress Report", styles["Title"]),
        Paragraph(f"{data['start']} to {data['end']} | Calendar dates: Asia/Singapore", styles["Normal"]), Spacer(1, 12)]
    if data["has_demo_data"]:
        story += [Paragraph("DEMO DATA - fictional test records included", styles["Heading2"])]
    story += [Paragraph("These logs show recorded trends, not proof that recommendations caused a change. Missing values are not treated as zero.", styles["Normal"]), Spacer(1, 12)]
    if not data["points"]:
        story.append(Paragraph(data["empty_message"], styles["Normal"]))
    else:
        table = [["Metric", "Recorded days", "Latest", "Average", "Change"]]
        fmt = lambda value: "Not available" if value is None else str(value)
        for key, meta in METRICS.items():
            row = data["summary"][key]
            table.append([meta["label"]+" ("+meta["unit"]+")", str(row["count"]), fmt(row["latest"]), fmt(row["average"]), fmt(row["change"])])
        summary_table = Table(table, colWidths=[145, 85, 85, 85, 85], repeatRows=1)
        summary_table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#146c57')),
            ('TEXTCOLOR',(0,0),(-1,0),colors.white),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),
            ('FONTSIZE',(0,0),(-1,-1),8),('BOTTOMPADDING',(0,0),(-1,-1),9),
            ('TOPPADDING',(0,0),(-1,-1),9),('GRID',(0,0),(-1,-1),0.25,colors.HexColor('#d4e3dd'))]))
        story += [summary_table, Spacer(1, 16)]
        start = date.fromisoformat(data['start']); end = date.fromisoformat(data['end'])
        duration = max(1, (end-start).days)
        for key, meta in METRICS.items():
            values = [(date.fromisoformat(p['date']), p[key]) for p in data['points'] if p[key] is not None]
            if not values: continue
            drawing = Drawing(485, 165)
            left, bottom, width, height = 48, 28, 420, 115
            low = min(value for _,value in values); high = max(value for _,value in values)
            padding = max((high-low)*0.1, 1)
            low -= padding; high += padding
            for index in range(4):
                y = bottom+height*index/3
                drawing.add(Line(left,y,left+width,y,strokeColor=colors.HexColor('#d4e3dd')))
                drawing.add(String(0,y-3,f"{low+(high-low)*index/3:.1f}",fontSize=8))
            previous = None
            for day,value in values:
                x = left+width*(day-start).days/duration
                y = bottom+height*(value-low)/(high-low)
                if previous and (day-previous[0]).days==1:
                    drawing.add(Line(previous[1],previous[2],x,y,strokeColor=colors.HexColor('#146c57'),strokeWidth=1.5))
                drawing.add(Circle(x,y,2.5,fillColor=colors.HexColor('#146c57'),strokeColor=None))
                previous = (day,x,y)
            drawing.add(String(left,8,data['start'],fontSize=8))
            drawing.add(String(left+width-50,8,data['end'],fontSize=8))
            story.append(KeepTogether([Paragraph(meta['label']+" ("+meta['unit']+")",styles['Heading2']), drawing, Spacer(1,10)]))
    def footer(canvas, document):
        canvas.setFont('Helvetica',8)
        canvas.drawString(40,24,'HealthLens | Personal progress - keep this report private')
        canvas.drawRightString(A4[0]-40,24,str(document.page))
    SimpleDocTemplate(stream,pagesize=A4,rightMargin=40,leftMargin=40,topMargin=36,bottomMargin=40).build(story,onFirstPage=footer,onLaterPages=footer)
    return stream.getvalue()


@app.get("/api/analytics/report.pdf")
def export_progress(start: date | None = Query(default=None), end: date | None = Query(default=None),
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    start, end = progress_range(start, end)
    data = progress_data(db, user.id, start, end)
    pdf = progress_pdf(data)
    return Response(pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="HealthLens-progress-{start}-{end}.pdf"',
        "Cache-Control": "no-store"})


@app.get("/api/dietary/plan")
def dietary_plan(week: date | None = Query(default=None), q: str = Query(default="", max_length=100),
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    today = datetime.now(ZoneInfo("Asia/Singapore")).date()
    selected = week or today
    if not today - timedelta(days=366) <= selected <= today + timedelta(days=90):
        raise HTTPException(422, "Choose a week within the past year or next 90 days")
    start = selected - timedelta(days=selected.weekday())
    # Lock the owner so two first requests cannot create duplicate schedules.
    user = db.scalar(select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True))
    relevant = {key:user.profile.get(key) for key in ("diet","allergies","age","height_cm","weight_kg","goals")}
    signature = digest(json.dumps({"profile":relevant,"catalog":CATALOG_VERSION}, sort_keys=True))
    stored = db.scalar(select(MealSchedule).where(MealSchedule.user_id==user.id,MealSchedule.week_start==start))
    if not stored or stored.profile_signature != signature:
        plan = build_plan(user.profile, start)
        if stored:
            stored.plan=plan;stored.profile_signature=signature;stored.updated_at=time.time()
        else:
            stored=MealSchedule(id=str(uuid4()),user_id=user.id,week_start=start,profile_signature=signature,plan=plan,updated_at=time.time())
            db.add(stored)
        db.commit()
    result = filter_plan(stored.plan, q)
    result["updated_at"] = stored.updated_at
    return result


ArticleCategory = Literal["all", "nutrition", "fitness", "sleep", "mental_health"]


def article_metadata(article):
    return {"slug":article.slug,"title":article.title,"summary":article.summary,
        "category":article.category,"category_label":CATEGORIES.get(article.category, article.category),
        "source_name":article.source_name,"source_checked_on":article.source_checked_on.isoformat(),
        "content_type":"HealthLens educational summary"}


@app.get("/api/articles")
def list_articles(category: ArticleCategory = Query(default="all"), q: str = Query(default="",max_length=100),
                  page: int = Query(default=1,ge=1,le=10000),
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    filters = [HealthArticle.is_available.is_(True)]
    if category != "all": filters.append(HealthArticle.category==category)
    query = q.strip()
    if query:
        # SQLAlchemy contains(autoescape=True) treats percent/underscore literally.
        filters.append(or_(HealthArticle.title.icontains(query,autoescape=True), HealthArticle.summary.icontains(query,autoescape=True)))
    total = db.scalar(select(func.count()).select_from(HealthArticle).where(*filters))
    articles = db.scalars(select(HealthArticle).where(*filters).order_by(HealthArticle.source_checked_on.desc(),HealthArticle.slug).offset((page-1)*6).limit(6)).all()
    return {"articles":[article_metadata(article) for article in articles],"total":total,"page":page,"page_size":6,
        "categories":CATEGORIES,"category":category,"query":query,
        "empty_message":("No articles match your search" if query else "No articles found for this category") if not articles else None,
        "notice":"Curated educational summaries with source links, not a live news feed or personalized medical advice."}


@app.get("/api/articles/{slug}")
def read_article(slug: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if len(slug)>100:
        raise HTTPException(404,"This article is currently unavailable")
    article = db.get(HealthArticle,slug)
    if not article or not article.is_available:
        raise HTTPException(404,"This article is currently unavailable")
    return {**article_metadata(article),"paragraphs":article.paragraphs,"source_url":article.source_url,
        "attribution":"Original HealthLens summary based on the linked source; not the publisher's full article. Source check is not a clinical review.",
        "notice":"For general education only. For concerns about your health, consult a qualified professional."}


WellbeingCategory = Literal["sleep","stress"]

class WellbeingRequest(StrictModel):
    category: WellbeingCategory


def wellbeing_context(db, user, category):
    today=datetime.now(ZoneInfo("Asia/Singapore")).date()
    logs=db.scalars(select(ProgressLog).where(ProgressLog.user_id==user.id,
        ProgressLog.logged_on>=today-timedelta(days=6),ProgressLog.logged_on<=today,
        ProgressLog.source=="user").order_by(ProgressLog.logged_on)).all()
    sleep_values=[row.sleep_hours for row in logs if row.sleep_hours is not None and 0<=row.sleep_hours<=24]
    stress_values=[row.stress_level for row in logs if row.stress_level is not None and 1<=row.stress_level<=10]
    profile=user.profile
    age=profile.get("age")
    stress=profile.get("stress_level")
    context={"age":age if isinstance(age,int) and not isinstance(age,bool) and 18<=age<=120 else None,
             "sleep_goal":"sleep_quality" in (profile.get("goals") or []),
             "stress_level":stress if isinstance(stress,(int,float)) and not isinstance(stress,bool) and 1<=stress<=10 else None,
             "recent_sleep_average":round(sum(sleep_values)/len(sleep_values),2) if sleep_values else None,
             "recent_sleep_entries":len(sleep_values),
             "recent_stress_average":round(sum(stress_values)/len(stress_values),2) if stress_values else None,
             "recent_stress_entries":len(stress_values),"log_window_start":(today-timedelta(days=6)).isoformat(),"log_window_end":today.isoformat()}
    # Minimise the model input to fields used by the selected category.
    if category=="sleep":
        context.pop("stress_level");context.pop("recent_stress_average");context.pop("recent_stress_entries")
    else:
        context.pop("sleep_goal");context.pop("recent_sleep_average");context.pop("recent_sleep_entries")
    missing=[]
    if context["age"] is None:missing.append("adult age")
    if not profile.get("goals"):missing.append("health goals")
    if category=="sleep" and not context["sleep_goal"] and context["recent_sleep_average"] is None:missing.append("sleep goal or recent sleep logs")
    if category=="stress" and context["stress_level"] is None and context["recent_stress_average"] is None:missing.append("stress level or recent stress logs")
    return context,missing


def advice_response(advice):
    return {"id":advice.id,"category":advice.category,"generated_at":advice.generated_at,
        "input_used":advice.context,"recommendations":advice.tips,"model":advice.model_name,
        "method":"AI-selected and ordered source-based lifestyle tips; context notes are deterministic, not SHAP explanations.",
        "catalogue_version":advice.catalogue_version,
        "notice":"General lifestyle support, not diagnosis or treatment. If sleep or stress problems persist or affect your daily life, speak with a qualified professional."}


@app.get("/api/wellbeing")
def get_wellbeing(category: WellbeingCategory = Query(default="sleep"),user: User = Depends(current_user),db: Session = Depends(get_db)):
    context,missing=wellbeing_context(db,user,category)
    advice=db.scalar(select(WellbeingAdvice).where(WellbeingAdvice.user_id==user.id,WellbeingAdvice.category==category).order_by(WellbeingAdvice.generated_at.desc(),WellbeingAdvice.id).limit(1))
    return {"category":category,"input_preview":context,"missing_fields":missing,
        "profile_message":"Please update your health profile to receive personalized advice" if missing else None,
        "latest":advice_response(advice) if advice else None}


@app.post("/api/wellbeing/generate",status_code=201)
async def generate_wellbeing(payload: WellbeingRequest,request: Request,user: User = Depends(current_user),db: Session = Depends(get_db)):
    context,missing=wellbeing_context(db,user,payload.category)
    if missing:
        raise HTTPException(422,"Please update your health profile to receive personalized advice")
    # Reserve a per-account/category cooldown without holding a database lock
    # while the model runs. A separate gateway limit is still needed in production.
    db.scalar(select(User).where(User.id==user.id).with_for_update())
    key=user.id+":"+payload.category
    attempt=db.get(WellbeingAttempt,key)
    now=time.time()
    if attempt and attempt.next_allowed>now:
        wait=max(1,int(attempt.next_allowed-now)+1)
        raise HTTPException(429,"A request is already in progress or was just attempted. Please wait and retry.",headers={"Retry-After":str(wait)})
    if attempt:attempt.next_allowed=now+180
    else:db.add(WellbeingAttempt(key=key,next_allowed=now+180))
    db.commit()
    try:
        ids=await choose_tips(payload.category,context)
        # Defence in depth if the service adapter is replaced later.
        from .wellbeing import TIPS
        if not 2<=len(ids)<=3 or len(set(ids))!=len(ids) or any(id not in TIPS or TIPS[id]["category"]!=payload.category for id in ids):
            raise HTTPException(503,"Unable to generate recommendations. Please try again later.")
        db.expire_all()
        # Sessions can expire or be revoked while a slow local model is running.
        user=current_user(request,db)
        current_context,current_missing=wellbeing_context(db,user,payload.category)
        if current_missing or current_context!=context:
            raise HTTPException(409,"Your profile or recent logs changed. Please refresh and generate again.")
        advice=WellbeingAdvice(id=str(uuid4()),user_id=user.id,category=payload.category,generated_at=time.time(),
            context=context,tips=wellbeing_tips(ids,payload.category,context),
            model_name=os.getenv("OLLAMA_MODEL","llama3.2:3b"),catalogue_version=WELLBEING_VERSION)
        db.add(advice);db.commit()
        return advice_response(advice)
    finally:
        # Retain a short retry cooldown after success or failure; clear only the
        # reservation owned by this request so a later request isn't overwritten.
        db.rollback()
        stored=db.get(WellbeingAttempt,key)
        if stored and stored.next_allowed==now+180:
            stored.next_allowed=time.time()+15;db.commit()
