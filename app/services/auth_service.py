from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import get_session_from_settings
from app.models.auth_session import AuthSession
from app.models.user import User


AUTH_COOKIE_NAME = "research_worker_session"
PASSWORD_HASH_ITERATIONS = 210_000


class AuthService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    def create_user(self, *, email: str, password: str, display_name: str | None = None) -> User:
        normalized_email = self._normalize_email(email)
        existing = self.session.scalar(select(User).where(User.email == normalized_email))
        if existing is not None:
            raise ValueError("Email is already registered.")

        user = User(
            email=normalized_email,
            display_name=display_name.strip() if display_name and display_name.strip() else None,
            password_hash=self._hash_password(password),
        )
        self.session.add(user)
        self.session.commit()
        self.session.refresh(user)
        return user

    def authenticate_user(self, *, email: str, password: str) -> User | None:
        normalized_email = self._normalize_email(email)
        user = self.session.scalar(select(User).where(User.email == normalized_email))
        if user is None:
            return None
        return user if self._verify_password(password, user.password_hash) else None

    def create_session(self, user: User) -> tuple[str, AuthSession]:
        raw_token = secrets.token_urlsafe(48)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=max(60, self.settings.auth_session_ttl_seconds))
        auth_session = AuthSession(
            user_id=user.id,
            token_hash=self._hash_token(raw_token),
            expires_at=expires_at,
        )
        self.session.add(auth_session)
        self.session.commit()
        self.session.refresh(auth_session)
        return raw_token, auth_session

    def get_user_for_token(self, raw_token: str | None) -> User | None:
        if not raw_token:
            return None

        now = datetime.now(timezone.utc)
        token_hash = self._hash_token(raw_token)
        auth_session = self.session.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash))
        if auth_session is None:
            return None

        expires_at = auth_session.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= now:
            self.session.delete(auth_session)
            self.session.commit()
            return None

        user = self.session.get(User, auth_session.user_id)
        if user is None:
            self.session.delete(auth_session)
            self.session.commit()
            return None

        auth_session.last_seen_at = now
        self.session.add(auth_session)
        self.session.commit()
        return user

    def delete_session(self, raw_token: str | None) -> None:
        if not raw_token:
            return
        self.session.execute(delete(AuthSession).where(AuthSession.token_hash == self._hash_token(raw_token)))
        self.session.commit()

    @staticmethod
    def _normalize_email(email: str) -> str:
        return email.strip().lower()

    @staticmethod
    def _hash_password(password: str) -> str:
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            PASSWORD_HASH_ITERATIONS,
        )
        return "$".join(
            [
                "pbkdf2_sha256",
                str(PASSWORD_HASH_ITERATIONS),
                base64.urlsafe_b64encode(salt).decode("ascii"),
                base64.urlsafe_b64encode(digest).decode("ascii"),
            ]
        )

    @staticmethod
    def _verify_password(password: str, stored_hash: str) -> bool:
        try:
            algorithm, iterations, salt_b64, digest_b64 = stored_hash.split("$", 3)
            if algorithm != "pbkdf2_sha256":
                return False
            salt = base64.urlsafe_b64decode(salt_b64.encode("ascii"))
            expected = base64.urlsafe_b64decode(digest_b64.encode("ascii"))
            actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
        except Exception:
            return False
        return hmac.compare_digest(actual, expected)

    @staticmethod
    def _hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def get_session(request: Request):
    yield from get_session_from_settings(request.app.state.settings)


def get_current_user(
    request: Request,
    session: Session = Depends(get_session),
) -> User:
    user = AuthService(session=session, settings=request.app.state.settings).get_user_for_token(
        request.cookies.get(AUTH_COOKIE_NAME)
    )
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    return user
