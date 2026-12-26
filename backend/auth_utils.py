"""Authentication helpers for ghostel.app."""
import os
import uuid
import httpx
from pathlib import Path
from urllib.parse import urlsplit, quote
import jwt
import bcrypt
from datetime import datetime, timezone, timedelta
from fastapi import HTTPException, Request
from ghostel_client import request_upstream_token, decrypt_upstream_session

JWT_ALGORITHM = "HS256"


def get_jwt_secret() -> str:
    return os.environ["JWT_SECRET"]


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: str, email: str, role: str, auth_version: int = 0) -> str:
    lifetime_minutes = max(5, int(os.environ.get("ACCESS_TOKEN_MINUTES", "60")))
    payload = {
        "sub": user_id,
        "auth_version": auth_version,
        "email": email,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=lifetime_minutes),
        "type": "access",
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


def create_refresh_token(user_id: str, auth_version: int = 0) -> str:
    payload = {
        "sub": user_id,
        "auth_version": auth_version,
        "exp": datetime.now(timezone.utc) + timedelta(days=7),
        "type": "refresh",
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    return jwt.decode(token, get_jwt_secret(), algorithms=[JWT_ALGORITHM])


def extract_token(request: Request) -> str | None:
    token = request.cookies.get("access_token")
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
    return token


async def get_current_user(request: Request, db):
    token = extract_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = decode_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Invalid token type")
    if payload.get("jti") and await db.revoked_tokens.find_one({"jti": payload["jti"]}, {"_id": 1}):
        raise HTTPException(status_code=401, detail="Token revoked")
    user = await db.users.find_one({"id": payload["sub"]})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    await validate_credential_version(db, user, payload)
    if user.get("role") == "admin" and user.get("upstream_session_enc"):
        try:
            request_upstream_token.set(decrypt_upstream_session(user["upstream_session_enc"]))
        except Exception:
            raise HTTPException(401, detail="Sign in again to renew the administrator session")
    user.pop("upstream_session_enc", None)
    user.pop("_id", None)
    user.pop("password_hash", None)
    return user


async def require_admin(request: Request, db):
    user = await get_current_user(request, db)
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Brak dostępu do panelu administracyjnego")
    return user


async def validate_credential_version(db, user: dict, payload: dict) -> None:
    """A server-only credential reads a version number, never account secrets.

    Production uses the API bound to loopback. Nginx blocks /api/internal/.
    Any outage or configuration error fails closed, including refresh cookies.
    """
    if os.environ.get("GHOSTEL_API_URL"):
        try:
            base = os.environ["GHOSTEL_AUTH_STATE_URL"].rstrip("/")
            parts = urlsplit(base)
            if (parts.scheme not in ("http", "https") or not parts.hostname or parts.query or parts.fragment
                or parts.username or parts.password or
                (parts.scheme == "http" and parts.hostname not in ("127.0.0.1", "::1"))):
                raise ValueError("Invalid auth state URL")
            key = Path(os.environ["AUTH_STATE_KEY_PATH"]).read_text().strip()
            if len(key) < 32:
                raise ValueError("Auth state key unavailable")
            async with httpx.AsyncClient(timeout=3.0) as client:
                response = await client.get(base + "/" + quote(user["id"], safe=""),
                                            headers={"Authorization": "Bearer " + key})
            if response.status_code == 404:
                raise HTTPException(401, detail="Account unavailable")
            response.raise_for_status()
            current = response.json()
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, detail="Account security is temporarily unavailable")
    else:
        current = user
    if not current or int(current.get("auth_version") or 0) != int(payload.get("auth_version") or 0):
        raise HTTPException(401, detail="Password changed. Sign in again.")
