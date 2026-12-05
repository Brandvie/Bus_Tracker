"""Security helpers for the Bus Tracker backend.

Two kinds of callers, two kinds of protection (as in docs/frontend-api-contract.md):

  1. The Raspberry Pi (camera/sensor)  -> secret API key in the X-API-Key header
  2. People using the web pages        -> login with username + password, then a
                                          session cookie (HttpOnly, SameSite=Strict)

Roles: "driver" (may reset the count, set the capacity, see camera history)
       "passenger" (read only)

Secrets live in the .env file only. They are never written in the code and
never committed to GitHub.
"""

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from fastapi import HTTPException, Header, Request

from database import get_connection

load_dotenv()

COOKIE_NAME = "sid"
SESSION_HOURS = 8
PBKDF2_ROUNDS = 200_000


# ---------- settings (read from .env) ----------

def get_api_key():
    return os.getenv("API_KEY", "")


def cookie_secure():
    # Set COOKIE_SECURE=true when the site is served over HTTPS
    return os.getenv("COOKIE_SECURE", "false").lower() == "true"


def check_settings():
    """Stop the server at start-up if the API key is missing or too weak."""
    if len(get_api_key()) < 16:
        raise RuntimeError(
            "Insecure or missing settings in .env: API_KEY must be at least "
            "16 characters. See .env.example"
        )


# ---------- passwords (never stored in plain text) ----------

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt, PBKDF2_ROUNDS
    )
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, rounds, salt_hex, digest_hex = stored.split("$")
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode(),
            bytes.fromhex(salt_hex), int(rounds)
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except Exception:
        return False


# a fixed fake hash, so a wrong username takes as long as a wrong password
DUMMY_HASH = hash_password("not-a-real-password")


# ---------- sessions (stored on the server, so logout really logs out) ----------

def _token_hash(token: str) -> str:
    # only the hash is stored, so a copy of the database cannot be used to log in
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(username: str) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    connection = get_connection()

    try:
        # clean up old sessions
        connection.execute(
            "DELETE FROM sessions WHERE expires_at < ?", (now.isoformat(),)
        )
        connection.execute(
            "INSERT INTO sessions (token_hash, username, expires_at) "
            "VALUES (?, ?, ?)",
            (_token_hash(token), username,
             (now + timedelta(hours=SESSION_HOURS)).isoformat())
        )
        connection.commit()
    finally:
        connection.close()

    return token


def delete_session(token: str):
    connection = get_connection()

    try:
        connection.execute(
            "DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),)
        )
        connection.commit()
    finally:
        connection.close()


def get_current_user(request: Request):
    """Return {"username", "role"} for a valid session cookie, else None."""
    token = request.cookies.get(COOKIE_NAME)

    if not token:
        return None

    connection = get_connection()

    try:
        row = connection.execute("""
            SELECT u.username, u.role
            FROM sessions s
            JOIN users u ON u.username = s.username
            WHERE s.token_hash = ? AND s.expires_at > ?
        """, (_token_hash(token),
              datetime.now(timezone.utc).isoformat())).fetchone()
    finally:
        connection.close()

    return dict(row) if row else None


# ---------- FastAPI dependencies (put them on a route to protect it) ----------

def require_device_key(x_api_key: str | None = Header(default=None)):
    """Only devices that know the secret API key may send data."""
    expected = get_api_key()
    if (not x_api_key or not expected
            or not hmac.compare_digest(x_api_key, expected)):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


def require_user(request: Request):
    """Any signed-in user (driver or passenger)."""
    user = get_current_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


def require_driver(request: Request):
    """Only a signed-in driver. A passenger gets 403."""
    user = require_user(request)
    if user["role"] != "driver":
        raise HTTPException(status_code=403, detail="Not allowed")
    return user
