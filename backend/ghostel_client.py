"""Client for upstream ghostel.app API."""
import os
import time
import base64
import hashlib
from contextvars import ContextVar
from cryptography.fernet import Fernet
import httpx
from typing import Optional
from fastapi import HTTPException

request_upstream_token = ContextVar("ghostel_upstream_token", default=None)


def _session_cipher():
    # Domain-separated key from the existing random website signing secret.
    material = ("ghostel-panel-upstream-session-v1\0" + os.environ["JWT_SECRET"]).encode()
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(material).digest()))


def encrypt_upstream_session(token: str) -> str:
    return _session_cipher().encrypt(token.encode()).decode()


def decrypt_upstream_session(value: str) -> str:
    return _session_cipher().decrypt(value.encode(), ttl=7 * 86400).decode()


class GhostelClient:
    def __init__(self):
        self.base = os.environ.get("GHOSTEL_API_URL", "").rstrip("/")
        self.email = os.environ.get("GHOSTEL_ADMIN_EMAIL", "")
        self.password = os.environ.get("GHOSTEL_ADMIN_PASSWORD", "")
        self._token: Optional[str] = None
        self._token_expires_at: float = 0
        self._client = httpx.AsyncClient(timeout=15.0)

    @property
    def is_configured(self) -> bool:
        return bool(self.base and (request_upstream_token.get() or (self.email and self.password)))

    @property
    def has_public_api(self) -> bool:
        return bool(self.base)

    async def close(self):
        await self._client.aclose()

    async def _login(self) -> str:
        r = await self._client.post(
            f"{self.base}/auth/login",
            json={"email": self.email, "password": self.password},
        )
        r.raise_for_status()
        data = r.json()
        self._token = data["access_token"]
        # JWT exp; refresh every ~10 minutes regardless
        self._token_expires_at = time.time() + 10 * 60
        return self._token

    async def _ensure_token(self) -> str:
        if not self._token or time.time() >= self._token_expires_at:
            return await self._login()
        return self._token

    async def _request(self, method: str, path: str, **kw) -> httpx.Response:
        delegated = request_upstream_token.get()
        token = delegated or await self._ensure_token()
        headers = kw.pop("headers", {})
        headers["Authorization"] = f"Bearer {token}"
        url = f"{self.base}{path}"
        r = await self._client.request(method, url, headers=headers, **kw)
        if r.status_code == 401 and not delegated:
            # token expired, re-login once
            await self._login()
            headers["Authorization"] = f"Bearer {self._token}"
            r = await self._client.request(method, url, headers=headers, **kw)
        return r

    async def public_login(self, email: str, password: str, totp_code: str | None = None) -> dict:
        payload = {"email": email, "password": password}
        if totp_code:
            payload["totp_code"] = totp_code
        r = await self._client.post(f"{self.base}/auth/login", json=payload)
        r.raise_for_status()
        return r.json()

    async def session_user(self, token: str) -> dict:
        try:
            response = await self._client.get(f"{self.base}/auth/me",
                headers={"Authorization": "Bearer " + token}, timeout=3.0)
            if response.status_code in (401, 403, 404):
                raise HTTPException(401, detail="Account session revoked. Sign in again.")
            response.raise_for_status()
            return response.json()
        except HTTPException:
            raise
        except (httpx.HTTPError, ValueError):
            raise HTTPException(503, detail="Account security is temporarily unavailable")

    async def logout_session(self, token: str) -> None:
        await self._client.post(f"{self.base}/auth/logout",
            headers={"Authorization": "Bearer " + token}, timeout=3.0)

    async def change_password(self, token: str, payload: dict) -> dict:
        headers = {"Authorization": "Bearer " + token}
        try:
            response = await self._client.post(f"{self.base}/auth/change-password", headers=headers, json=payload)
            response.raise_for_status()
            return response.json()
        finally:
            # Never keep a reauthentication session created only for this action.
            try:
                await self._client.post(f"{self.base}/auth/logout", headers=headers)
            except httpx.RequestError:
                pass

    async def public_register(
        self,
        *,
        email: str,
        password: str,
        name: str,
        title: str = "",
        username: str | None = None,
    ) -> dict:
        payload = {"email": email, "password": password, "name": name, "title": title}
        if username:
            payload["username"] = username
        r = await self._client.post(f"{self.base}/auth/register", json=payload)
        r.raise_for_status()
        return r.json()

    async def stats(self) -> dict:
        r = await self._request("GET", "/admin/stats")
        r.raise_for_status()
        return r.json()

    async def users(self) -> list:
        r = await self._request("GET", "/admin/users")
        r.raise_for_status()
        return r.json()

    async def delete_user(self, user_id: str) -> bool:
        r = await self._request("DELETE", f"/admin/users/{user_id}")
        return r.status_code in (200, 204)

    async def conversations(self) -> list:
        """Fetches admin's own conversations (limited but useful)."""
        r = await self._request("GET", "/conversations")
        if r.status_code != 200:
            return []
        return r.json()

    async def announcements(self) -> list:
        r = await self._request("GET", "/admin/announcements")
        r.raise_for_status()
        return r.json()

    async def create_announcement(self, payload: dict) -> dict:
        r = await self._request("POST", "/admin/announcements", json=payload)
        r.raise_for_status()
        return r.json()

    async def update_announcement(self, announcement_id: str, payload: dict) -> dict:
        r = await self._request("PATCH", f"/admin/announcements/{announcement_id}", json=payload)
        r.raise_for_status()
        return r.json()

    async def announcement_action(self, announcement_id: str, action: str) -> dict:
        if action == "archive":
            r = await self._request("DELETE", f"/admin/announcements/{announcement_id}")
        else:
            r = await self._request("POST", f"/admin/announcements/{announcement_id}/{action}")
        r.raise_for_status()
        return r.json()


# singleton
ghostel_client = GhostelClient()
