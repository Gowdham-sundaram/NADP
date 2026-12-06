from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from base64 import urlsafe_b64decode, urlsafe_b64encode
from hashlib import scrypt, sha256
import hmac
import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal, get_db
from app.models.auth import AuthSession, AuthUser


AUTH_COOKIE_NAME = "ofi_aip_session"
AUTH_COOKIE_PATH = "/api/v1"
PASSWORD_SCRYPT_N = 16_384
PASSWORD_SCRYPT_R = 8
PASSWORD_SCRYPT_P = 1
PASSWORD_MIN_LENGTH = 12

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    email: str
    role: str


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("Enter a valid email address.")
        return normalized


def normalize_email(email: str) -> str:
    return email.strip().lower()


def is_valid_email(email: str) -> bool:
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalize_email(email)))


def hash_password(password: str) -> str:
    if len(password) < PASSWORD_MIN_LENGTH:
        raise ValueError(f"Password must be at least {PASSWORD_MIN_LENGTH} characters.")
    if len(password) > 1024:
        raise ValueError("Password must be no more than 1024 characters.")
    salt = secrets.token_bytes(16)
    digest = scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=PASSWORD_SCRYPT_N,
        r=PASSWORD_SCRYPT_R,
        p=PASSWORD_SCRYPT_P,
        dklen=64,
    )
    salt_text = urlsafe_b64encode(salt).decode("ascii")
    digest_text = urlsafe_b64encode(digest).decode("ascii")
    return f"scrypt${PASSWORD_SCRYPT_N}${PASSWORD_SCRYPT_R}${PASSWORD_SCRYPT_P}${salt_text}${digest_text}"


def verify_password(password: str, encoded_hash: str) -> bool:
    try:
        scheme, n_text, r_text, p_text, salt_text, digest_text = encoded_hash.split("$")
        if (
            scheme != "scrypt"
            or int(n_text) != PASSWORD_SCRYPT_N
            or int(r_text) != PASSWORD_SCRYPT_R
            or int(p_text) != PASSWORD_SCRYPT_P
        ):
            return False
        salt = urlsafe_b64decode(salt_text.encode("ascii"))
        expected = urlsafe_b64decode(digest_text.encode("ascii"))
        if len(salt) != 16 or len(expected) != 64:
            return False
        actual = scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=PASSWORD_SCRYPT_N,
            r=PASSWORD_SCRYPT_R,
            p=PASSWORD_SCRYPT_P,
            dklen=len(expected),
        )
    except (ValueError, TypeError, UnicodeEncodeError):
        return False
    return hmac.compare_digest(actual, expected)


def session_token_hash(token: str) -> str:
    return sha256(token.encode("ascii")).hexdigest()


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def get_authenticated_user(token: str | None) -> AuthenticatedUser | None:
    if not token or len(token) > 128:
        return None

    with SessionLocal() as db:
        auth_session = db.scalar(
            select(AuthSession).where(
                AuthSession.token_hash == session_token_hash(token),
                AuthSession.revoked_at.is_(None),
            )
        )
        if not auth_session:
            return None
        user = db.get(AuthUser, auth_session.user_id)
        if not user or not user.is_active:
            return None
        if _as_utc(auth_session.expires_at) <= datetime.now(timezone.utc):
            auth_session.revoked_at = datetime.now(timezone.utc)
            db.commit()
            return None
        return AuthenticatedUser(id=user.id, email=user.email, role=user.role)


def _set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        max_age=settings.auth_session_hours * 60 * 60,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
        path=AUTH_COOKIE_PATH,
    )
    response.headers["Cache-Control"] = "no-store"


@router.post("/login")
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(AuthUser).where(AuthUser.email == payload.email))
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.auth_session_hours)
    db.add(AuthSession(
        user_id=user.id,
        token_hash=session_token_hash(token),
        expires_at=expires_at,
    ))
    db.commit()
    _set_auth_cookie(response, token)
    return {"user": {"id": user.id, "email": user.email, "role": user.role}}


@router.get("/session")
def current_session(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    user = get_authenticated_user(request.cookies.get(AUTH_COOKIE_NAME))
    if not user:
        if settings.public_demo_read_only:
            return {
                "user": {
                    "id": "public-demo",
                    "email": "Public demo",
                    "role": "read_only",
                    "is_guest": True,
                }
            }
        raise HTTPException(status_code=401, detail="Not authenticated.")
    return {"user": asdict(user)}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(AUTH_COOKIE_NAME)
    if token and len(token) <= 128:
        auth_session = db.scalar(
            select(AuthSession).where(
                AuthSession.token_hash == session_token_hash(token),
                AuthSession.revoked_at.is_(None),
            )
        )
        if auth_session:
            auth_session.revoked_at = datetime.now(timezone.utc)
            db.commit()
    response.delete_cookie(
        key=AUTH_COOKIE_NAME,
        path=AUTH_COOKIE_PATH,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
    )
    response.headers["Cache-Control"] = "no-store"
    return {"status": "signed_out"}
