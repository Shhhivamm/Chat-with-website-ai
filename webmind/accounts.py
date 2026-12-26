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
from pydantic import BaseModel, Field
from sqlalchemy import JSON, Column, Float, MetaData, String, Table, create_engine, select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

ROOT = Path(__file__).resolve().parents[1]
COOKIE = "wm_session"
SESSION_SECONDS = 60 * 60 * 24 * 14
router = APIRouter(prefix="/api/account")
metadata = MetaData()
users = Table("wm_users", metadata, Column("id", String, primary_key=True),
              Column("email", String, unique=True, nullable=False), Column("name", String),
              Column("password", String, nullable=False), Column("settings", JSON, nullable=False))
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
        return dict(row) if row else None


async def authenticate(request, call_next):
    path = request.url.path
    if not path.startswith("/api/"):
        return await call_next(request)
    if request.method != "GET" and request.headers.get("sec-fetch-site") == "cross-site":
        return JSONResponse({"detail": "Cross-site request blocked."}, status_code=403)
    raw = request.cookies.get(COOKIE)
    user = await run_in_threadpool(identity, raw) if raw else None
    request.state.user = user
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
    email: str = Field(max_length=254)
    password: str = Field(min_length=10, max_length=256)
    name: str = Field(default="", max_length=60)


@router.get("")
def profile(request: Request, response: Response):
    if not request.state.user and request.cookies.get(COOKIE):
        response.delete_cookie(COOKIE)
    return dict(user=request.state.user, required=required, cloud=cloud)


@router.post("/logout")
def logout(request: Request, response: Response):
    with engine.begin() as db:
        db.execute(sessions.delete().where(sessions.c.digest == digest(request.cookies.get(COOKIE, ""))))
    response.delete_cookie(COOKIE)


@router.post("/{action}")
def login(action: str, data: Credentials, request: Request, response: Response):
    email = data.email.strip().casefold()
    if action not in ("login", "register") or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(400, "Enter a valid email address.")
    host = request.client.host
    with guard:
        recent = [t for t in attempts.get(host, []) if t > time() - 60]
        if len(recent) >= 15:
            raise HTTPException(429, "Too many attempts. Try again in a minute.")
        attempts[host] = [*recent, time()]
    token = secrets.token_urlsafe(32)
    with engine.begin() as db:
        if action == "register":
            ident = uuid4().hex
            try:
                db.execute(users.insert().values(id=ident, email=email, name=data.name.strip() or email.split("@")[0],
                           password=hasher.hash(data.password), settings={}))
            except IntegrityError:
                raise HTTPException(409, "This email is already registered.")
        else:
            row = db.execute(select(users.c.id, users.c.password).where(users.c.email == email)).first()
            try:
                if not row or not hasher.verify(row.password, data.password):
                    raise HTTPException(401, "Incorrect email or password.")
            except VerifyMismatchError:
                raise HTTPException(401, "Incorrect email or password.")
            ident = row.id
        db.execute(sessions.delete().where((sessions.c.expires <= time()) |
                   (sessions.c.digest == digest(request.cookies.get(COOKIE, "")))))
        db.execute(sessions.insert().values(owner=ident, digest=digest(token), expires=time()+SESSION_SECONDS))
    response.set_cookie(COOKIE, token, httponly=True, secure=secure, samesite="lax", max_age=SESSION_SECONDS)
    return {"id": ident}


def save(ident, urls, turns):
    db = connection.get()
    clause = (chats.c.owner == owner.get()) & (chats.c.id == ident)
    values = dict(updated=time(), data=dict(urls=urls, turns=turns))
    if not db.execute(chats.update().where(clause).values(**values)).rowcount:
        db.execute(chats.insert().values(owner=owner.get(), id=ident, **values))
