import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from auth import (
    COOKIE_NAME, DUMMY_HASH, SESSION_HOURS, cookie_secure, create_session,
    delete_session, require_user, verify_password
)
from database import get_connection

# Matches docs/frontend-api-contract.md: /api/login, /api/logout, /api/me
router = APIRouter(
    prefix="/api",
    tags=["Authentication"]
)

# Brute-force protection: max 5 wrong logins per client per 5 minutes
MAX_FAILURES = 5
WINDOW_SECONDS = 300
failures = defaultdict(deque)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)


def too_many_failures(client):
    now = time.time()
    attempts = failures[client]
    while attempts and now - attempts[0] > WINDOW_SECONDS:
        attempts.popleft()
    return len(attempts) >= MAX_FAILURES


@router.post("/login")
def login(data: LoginRequest, request: Request, response: Response):

    client = request.client.host if request.client else "unknown"

    if too_many_failures(client):
        raise HTTPException(
            status_code=429,
            detail="Too many failed logins. Try again in a few minutes."
        )

    connection = get_connection()

    try:
        user = connection.execute(
            "SELECT username, password_hash, role FROM users "
            "WHERE username = ?",
            (data.username,)
        ).fetchone()
    finally:
        connection.close()

    # Always check a hash, so timing does not reveal which usernames exist
    stored = user["password_hash"] if user else DUMMY_HASH
    password_ok = verify_password(data.password, stored)

    if user is None or not password_ok:
        failures[client].append(time.time())
        # Same message for wrong username and wrong password
        raise HTTPException(status_code=401, detail="Bad credentials")

    failures[client].clear()

    token = create_session(user["username"])

    response.set_cookie(
        COOKIE_NAME, token,
        max_age=SESSION_HOURS * 3600,
        httponly=True,            # JavaScript can never read it
        samesite="strict",        # not sent from other websites (stops CSRF)
        secure=cookie_secure(),   # HTTPS only when COOKIE_SECURE=true
        path="/",
    )

    return {"username": user["username"], "role": user["role"]}


@router.post("/logout", status_code=204)
def logout(request: Request):

    token = request.cookies.get(COOKIE_NAME)

    if token:
        delete_session(token)

    response = Response(status_code=204)
    response.delete_cookie(COOKIE_NAME, path="/")
    return response


@router.get("/me")
def me(user: dict = Depends(require_user)):
    return {"username": user["username"], "role": user["role"]}
