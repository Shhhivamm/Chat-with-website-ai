"""Account sessions and database-backed research libraries."""
import os
import re
import secrets
from contextlib import contextmanager
from contextvars import ContextVar
from hashlib import sha256
from pathlib import Path
from threading import Lock
from time import time
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from google.auth.exceptions import GoogleAuthError, TransportError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from pydantic import BaseModel, Field
from sqlalchemy import JSON, Column, Float, MetaData, String, Table, create_engine, select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

ROOT = Path(__file__).resolve().parents[1]
COOKIE = "wm_session"
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
NONCE_COOKIE = "wm_google_nonce"
SESSION_SECONDS = 60 * 60 * 24 * 14
DEMO_SECONDS = 3600
demo_enabled = os.getenv("WEBMIND_DEMO", "1") == "1"
router = APIRouter(prefix="/api/account")
metadata = MetaData()
users = Table("wm_users", metadata, Column("id", String, primary_key=True),
              Column("email", String, unique=True, nullable=False), Column("name", String),
              Column("password", String, nullable=False), Column("settings", JSON, nullable=False))
google_users = Table("wm_google_users", metadata, Column("subject", String, primary_key=True),
                     Column("owner", String, unique=True, nullable=False))
sessions = Table("wm_sessions", metadata, Column("digest", String, primary_key=True),
                 Column("owner", String, nullable=False), Column("expires", Float, nullable=False))
chats = Table("wm_chats", metadata, Column("owner", String, primary_key=True),
              Column("id", String, primary_key=True), Column("updated", Float), Column("data", JSON))
owner = ContextVar("owner", default=None)
connection = ContextVar("connection", default=None)
guard = Lock()
hasher = PasswordHasher()
attempts = {}


def database(url):
    if url:
        if not url.startswith(("postgresql://", "postgres://", "postgresql+psycopg://")):
            raise ValueError("WEBMIND_DATABASE_URL must be a PostgreSQL URL")
        url = "postgresql+psycopg://" + url.split("://", 1)[1]
    else:
        url = "sqlite:///" + (ROOT / "webmind-accounts.sqlite3").as_posix()
    return create_engine(url, pool_pre_ping=True)


engine = database(os.getenv("WEBMIND_DATABASE_URL"))
cloud = engine.dialect.name == "postgresql"
required = cloud or os.getenv("WEBMIND_REQUIRE_LOGIN") == "1"
secure = os.getenv("WEBMIND_SECURE_COOKIES") == "1"


@contextmanager
def transaction():
    with guard:
        if owner.get() is None:
            yield
            return
        with engine.begin() as db:
            db.execute(select(users.c.id).where(users.c.id == owner.get()).with_for_update()).one()
            token = connection.set(db)
            try:
                yield
            finally:
                connection.reset(token)


def digest(token):
    return sha256(token.encode()).hexdigest()


def identity(token):
    with engine.connect() as db:
        row = db.execute(select(users.c.id, users.c.email, users.c.name)
                         .join(sessions, sessions.c.owner == users.c.id)
                         .where(sessions.c.digest == digest(token), sessions.c.expires > time())).mappings().first()
        return dict(row, demo=row.id.startswith("demo-")) if row else None


async def authenticate(request, call_next):
    path = request.url.path
    if not path.startswith("/api/"):
        return await call_next(request)
    if request.method != "GET" and request.headers.get("sec-fetch-site") == "cross-site":
        return JSONResponse({"detail": "Cross-site request blocked."}, status_code=403)
    raw = request.cookies.get(COOKIE)
    user = await run_in_threadpool(identity, raw) if raw else None
    request.state.user = user
    if user and user["demo"] and path in ("/api/pages", "/api/ask"):
        try:
            limit_attempts(request, "demo-research")
        except HTTPException as exc:
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    if not path.startswith("/api/account"):
        if not user and (required or raw):
            return JSONResponse({"detail": "Sign in to continue."}, status_code=401)
        if request.headers.get("X-WebMind-User", "") not in ("", user["id"] if user else "local"):
            return JSONResponse({"detail": "Account changed. Reload this tab."}, status_code=401)
    marker = owner.set(user["id"] if user else None)
    try:
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response
    finally:
        owner.reset(marker)


class Credentials(BaseModel):
    upgrade: bool = False
    email: str = Field(max_length=254)
    password: str = Field(min_length=10, max_length=256)
    name: str = Field(default="", max_length=60)


@router.get("")
def profile(request: Request, response: Response):
    if not request.state.user and request.cookies.get(COOKIE):
        response.delete_cookie(COOKIE)
    result = dict(user=request.state.user, required=required, cloud=cloud, demoEnabled=demo_enabled)
    if GOOGLE_CLIENT_ID and (not request.state.user or request.state.user["demo"]):
        nonce = request.cookies.get(NONCE_COOKIE) or secrets.token_urlsafe(32)
        response.set_cookie(NONCE_COOKIE, nonce, httponly=True, secure=secure, samesite="strict")
        result.update(googleClientId=GOOGLE_CLIENT_ID, googleNonce=digest(nonce))
    return result


@router.post("/logout")
def logout(request: Request, response: Response):
    with engine.begin() as db:
        db.execute(sessions.delete().where(sessions.c.digest == digest(request.cookies.get(COOKIE, ""))))
        if request.state.user and request.state.user["demo"]:
            remove_demos(db, [request.state.user["id"]])
    response.delete_cookie(COOKIE)


def limit_attempts(request, scope="login"):
    host = (scope, request.client.host)
    with guard:
        recent = [t for t in attempts.get(host, []) if t > time() - 60]
        if len(recent) >= 15:
            raise HTTPException(429, "Too many attempts. Try again in a minute.")
        attempts[host] = [*recent, time()]


def remove_demos(db, ids):
    if ids:
        db.execute(chats.delete().where(chats.c.owner.in_(ids)))
        db.execute(users.delete().where(users.c.id.in_(ids), users.c.id.startswith("demo-")))


@router.post("/demo")
def demo(request: Request, response: Response):
    if not demo_enabled:
        raise HTTPException(403, "Live demos are disabled.")
    if request.state.user or request.headers.get("X-WebMind-User") != "local":
        raise HTTPException(409, "Refresh the page to check your current account.")
    limit_attempts(request, "demo-login")
    ident = "demo-" + uuid4().hex
    sites = ["https://science.nasa.gov/mars/facts/", "https://science.nasa.gov/venus/facts/"]
    settings = {"_workspaces": {"general": {"name": "Space research", "urls": sites}}}
    with engine.begin() as db:
        db.execute(users.insert().values(id=ident, name="Demo Explorer",
                   email=ident + "@webmind.invalid", password="", settings=settings))
        return start_session(db, ident, request, response, DEMO_SECONDS)


class GoogleCredential(BaseModel):
    credential: str = Field(min_length=1, max_length=16384)
    upgrade: bool = False


def demo_to_upgrade(request, upgrade):
    user = request.state.user
    if upgrade:
        if not user or not user["demo"] or request.headers.get("X-WebMind-User") != user["id"]:
            raise HTTPException(409, "Demo session expired or changed. Reload the page.")
        return user["id"]
    if user and user["demo"]:
        raise HTTPException(409, "Use Sign up in the demo to keep your research.")
    return None


def create_account(db, demo_id, email, name, password):
    ident = uuid4().hex
    fields = dict(id=ident, email=email, name=name, password=password)
    if demo_id:
        # Change the temporary ID before session cleanup. Settings include workspaces,
        # saved URLs, and per-chat metadata. Keep chat IDs and contents unchanged.
        result = db.execute(users.update().where(users.c.id == demo_id).values(**fields))
        if result.rowcount != 1:
            raise HTTPException(409, "This demo has ended. Reload the page.")
        db.execute(chats.update().where(chats.c.owner == demo_id).values(owner=ident))
    else:
        db.execute(users.insert().values(**fields, settings={}))
    return ident


@router.post("/google")
def google_login(data: GoogleCredential, request: Request, response: Response):
    demo_id = demo_to_upgrade(request, data.upgrade)
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(503, "Google sign-in is not configured.")
    nonce = request.cookies.get(NONCE_COOKIE)
    if not nonce or "X-WebMind-User" not in request.headers:
        raise HTTPException(403, "Refresh the page and try again.")
    limit_attempts(request)
    try:
        claims = id_token.verify_oauth2_token(data.credential, GoogleRequest(), GOOGLE_CLIENT_ID)
    except TransportError:
        raise HTTPException(503, "Google is unavailable. Try again later.")
    except (ValueError, GoogleAuthError):
        raise HTTPException(401, "Google sign-in failed. Try again.")
    subject = claims.get("sub")
    email = (claims.get("email") or "").strip().casefold()
    if (claims.get("nonce") != digest(nonce) or not subject or not email
            or claims.get("email_verified") is not True):
        raise HTTPException(401, "Google could not verify your sign-in. Refresh and retry.")
    with engine.begin() as db:
        ident = db.scalar(select(google_users.c.owner).where(google_users.c.subject == subject))
        if ident and demo_id:
            raise HTTPException(409, "This Google account is already registered. Use a new email to keep your demo.")
        if not ident:
            name = (claims.get("name") or email.split("@")[0])[:60]
            try:
                ident = create_account(db, demo_id, email, name, "")
                db.execute(google_users.insert().values(subject=subject, owner=ident))
            except IntegrityError:
                if demo_id:
                    raise HTTPException(409, "Email already registered. Try a new email to keep your demo.")
                raise HTTPException(409, "Email already registered. Use your existing sign-in method.")
        return start_session(db, ident, request, response)


@router.post("/{action}")
def login(action: str, data: Credentials, request: Request, response: Response):
    demo_id = demo_to_upgrade(request, data.upgrade and action == "register")
    email = data.email.strip().casefold()
    if action not in ("login", "register") or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(400, "Enter a valid email address.")
    limit_attempts(request)
    with engine.begin() as db:
        if action == "register":
            try:
                ident = create_account(db, demo_id, email, data.name.strip() or email.split("@")[0],
                                       hasher.hash(data.password))
            except IntegrityError:
                raise HTTPException(409, "This email is already registered.")
        else:
            row = db.execute(select(users.c.id, users.c.password).where(users.c.email == email)).first()
            try:
                if not row or not row.password or not hasher.verify(row.password, data.password):
                    raise HTTPException(401, "Incorrect email or password.")
            except VerifyMismatchError:
                raise HTTPException(401, "Incorrect email or password.")
            ident = row.id
        return start_session(db, ident, request, response)


def start_session(db, ident, request, response, lifetime=SESSION_SECONDS):
    token = secrets.token_urlsafe(32)
    expired = (sessions.c.expires <= time()) | (sessions.c.digest == digest(request.cookies.get(COOKIE, "")))
    demos = db.scalars(select(sessions.c.owner).where(expired, sessions.c.owner.startswith("demo-"))).all()
    remove_demos(db, demos)
    db.execute(sessions.delete().where(expired))
    db.execute(sessions.insert().values(owner=ident, digest=digest(token), expires=time()+lifetime))
    response.delete_cookie(NONCE_COOKIE)
    response.set_cookie(COOKIE, token, httponly=True, secure=secure, samesite="lax", max_age=lifetime)
    return {"id": ident}


def save(ident, urls, turns):
    db = connection.get()
    clause = (chats.c.owner == owner.get()) & (chats.c.id == ident)
    values = dict(updated=time(), data=dict(urls=urls, turns=turns))
    if not db.execute(chats.update().where(clause).values(**values)).rowcount:
        db.execute(chats.insert().values(owner=owner.get(), id=ident, **values))
