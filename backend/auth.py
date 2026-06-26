"""
Emergent-managed Google authentication for AI GameForge.
"""

from __future__ import annotations
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

import httpx
from fastapi import APIRouter, Cookie, Header, HTTPException, Response
from pydantic import BaseModel

from db import db

router = APIRouter(prefix="/api/auth", tags=["auth"])

EMERGENT_AUTH_URL = (
    "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data"
)
SESSION_TTL_DAYS = 7
COOKIE_NAME = "session_token"


class SessionExchangeRequest(BaseModel):
    session_id: str


class UserOut(BaseModel):
    user_id: str
    email: str
    name: str
    picture: Optional[str] = None


async def _emergent_get_session(session_id: str) -> dict:
    async with httpx.AsyncClient(timeout=10.0) as c:
        r = await c.get(EMERGENT_AUTH_URL, headers={"X-Session-ID": session_id})
    if r.status_code != 200:
        raise HTTPException(status_code=401, detail="Invalid session_id")
    return r.json()


async def _upsert_user(profile: dict) -> str:
    email = profile["email"]
    existing = await db.users.find_one({"email": email}, {"_id": 0})
    if existing:
        user_id = existing["user_id"]
        await db.users.update_one(
            {"user_id": user_id},
            {"$set": {
                "name": profile.get("name", existing.get("name", "")),
                "picture": profile.get("picture", existing.get("picture")),
                "last_login_at": datetime.now(timezone.utc).isoformat(),
            }},
        )
        return user_id

    user_id = f"user_{uuid.uuid4().hex[:12]}"
    await db.users.insert_one({
        "user_id": user_id,
        "email": email,
        "name": profile.get("name", ""),
        "picture": profile.get("picture"),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "last_login_at": datetime.now(timezone.utc).isoformat(),
    })
    return user_id


async def _store_session(user_id: str, session_token: str) -> datetime:
    expires_at = datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS)
    await db.user_sessions.insert_one({
        "user_id": user_id,
        "session_token": session_token,
        "expires_at": expires_at.isoformat(),
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
    return expires_at


def _set_session_cookie(response: Response, token: str, max_age: int) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=max_age,
        httponly=True,
        secure=True,
        samesite="none",
        path="/",
    )


async def current_user(
    session_token: Optional[str] = Cookie(default=None, alias=COOKIE_NAME),
    authorization: Optional[str] = Header(default=None),
) -> dict:
    token = session_token
    if not token and authorization:
        if authorization.lower().startswith("bearer "):
            token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    session = await db.user_sessions.find_one(
        {"session_token": token}, {"_id": 0}
    )
    if not session:
        raise HTTPException(status_code=401, detail="Invalid session")

    expires_at = session["expires_at"]
    if isinstance(expires_at, str):
        expires_at = datetime.fromisoformat(expires_at)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Session expired")

    user = await db.users.find_one({"user_id": session["user_id"]}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


@router.post("/session", response_model=UserOut)
async def exchange_session(payload: SessionExchangeRequest, response: Response):
    profile = await _emergent_get_session(payload.session_id)
    user_id = await _upsert_user(profile)
    session_token = profile["session_token"]
    await _store_session(user_id, session_token)
    _set_session_cookie(response, session_token, SESSION_TTL_DAYS * 24 * 3600)
    return UserOut(
        user_id=user_id,
        email=profile["email"],
        name=profile.get("name", ""),
        picture=profile.get("picture"),
    )


@router.get("/me", response_model=UserOut)
async def me(session_token: Optional[str] = Cookie(default=None, alias=COOKIE_NAME),
             authorization: Optional[str] = Header(default=None)):
    user = await current_user(session_token=session_token, authorization=authorization)
    return UserOut(
        user_id=user["user_id"],
        email=user["email"],
        name=user.get("name", ""),
        picture=user.get("picture"),
    )


@router.post("/logout")
async def logout(response: Response,
                 session_token: Optional[str] = Cookie(default=None, alias=COOKIE_NAME)):
    if session_token:
        await db.user_sessions.delete_one({"session_token": session_token})
    response.delete_cookie(COOKIE_NAME, path="/", samesite="none", secure=True)
    return {"ok": True}
