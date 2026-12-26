"""One encrypted upstream identity per browser session, never per account."""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from pymongo import ReturnDocument
from ghostel_client import (ghostel_client, request_upstream_token,
                            encrypt_upstream_session, decrypt_upstream_session)


async def create_web_session(db, user: dict, upstream_token: str | None = None) -> str:
    if ghostel_client.has_public_api and not upstream_token:
        raise HTTPException(502, detail="Account API did not return a session")
    now = datetime.now(timezone.utc)
    sid = str(uuid.uuid4())
    record = {"id": sid, "user_id": user["id"],
              "auth_version": int(user.get("auth_version") or 0),
              "created_at": now, "expires_at": now + timedelta(days=7), "revoked_at": None}
    if upstream_token:
        record["upstream_session_enc"] = encrypt_upstream_session(upstream_token)
    await db.auth_sessions.insert_one(record)
    return sid


async def validate_web_session(db, user: dict, payload: dict) -> None:
    sid = payload.get("sid")
    # Old cookies cannot safely inherit the last upstream identity stored on a user.
    if not sid:
        if ghostel_client.has_public_api:
            raise HTTPException(401, detail="Sign in again to renew your browser session")
        return
    record = await db.auth_sessions.find_one({"id": sid, "user_id": user["id"],
        "revoked_at": None, "expires_at": {"$gt": datetime.now(timezone.utc)}})
    if not record or int(record.get("auth_version") or 0) != int(payload.get("auth_version") or 0):
        raise HTTPException(401, detail="Browser session expired or revoked")
    if not ghostel_client.has_public_api:
        return
    try:
        upstream = decrypt_upstream_session(record["upstream_session_enc"])
    except Exception:
        raise HTTPException(401, detail="Sign in again to renew your browser session")
    current = await ghostel_client.session_user(upstream)
    if (current.get("id") != user["id"] or
        int(current.get("auth_version") or 0) != int(payload.get("auth_version") or 0)):
        raise HTTPException(401, detail="Account session changed. Sign in again.")
    if current.get("status") == "blocked":
        raise HTTPException(403, detail="Account blocked")
    user["role"] = current.get("role", "user")
    if user["role"] == "admin":
        request_upstream_token.set(upstream)


async def revoke_web_session(db, payload: dict) -> None:
    if not payload.get("sid") or not payload.get("sub"):
        return
    record = await db.auth_sessions.find_one_and_update(
        {"id": payload["sid"], "user_id": payload["sub"], "revoked_at": None},
        {"$set": {"revoked_at": datetime.now(timezone.utc)}, "$unset": {"upstream_session_enc": ""}},
        return_document=ReturnDocument.BEFORE)
    if record and record.get("upstream_session_enc"):
        try:
            await ghostel_client.logout_session(decrypt_upstream_session(record["upstream_session_enc"]))
        except Exception:
            # The local row was already revoked; never restore it on network failure.
            pass
