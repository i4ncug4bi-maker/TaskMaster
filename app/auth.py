"""Bearer authentication with expiring JWTs and Argon2 password hashing."""
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError
from sqlalchemy.orm import Session

from app import models
from app.config import ACCESS_TOKEN_EXPIRE_MINUTES, SECRET_KEY
from app.database import get_db

ALGORITHM = "HS256"
ISSUER = "taskmaster"
AUDIENCE = "taskmaster-api"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")
password_hash = PasswordHash.recommended()
# Verify existing TaskMaster bcrypt_sha256 / bcrypt hashes, then upgrade to Argon2.
legacy_hash = CryptContext(schemes=["bcrypt_sha256", "bcrypt"])
DUMMY_HASH = password_hash.hash("not-a-real-account-password")


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def check_password(password: str, stored: str) -> tuple[bool, str | None]:
    if not 1 <= len(password) <= 128:
        return False, None
    try:
        if stored.startswith("$argon2"):
            return password_hash.verify_and_update(password, stored)
        if stored.startswith(("$bcrypt-sha256$", "$2a$", "$2b$", "$2y$")):
            # Raw bcrypt truncates after 72 bytes; do not accept ambiguous passwords.
            if not stored.startswith("$bcrypt-sha256$") and len(password.encode()) > 72:
                return False, None
            if legacy_hash.verify(password, stored):
                return True, hash_password(password)
    except (ValueError, TypeError, PwdlibError):
        return False, None
    return False, None


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return check_password(plain_password, hashed_password)[0]


def create_access_token(subject: str, expires_minutes: int = ACCESS_TOKEN_EXPIRE_MINUTES) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(subject), "iss": ISSUER, "aud": AUDIENCE,
        "iat": now, "exp": now + timedelta(minutes=expires_minutes),
    }
    return jwt.encode(claims, SECRET_KEY, algorithm=ALGORITHM)


def unauthorized(detail="Could not validate credentials"):
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> models.User:
    try:
        claims = jwt.decode(
            token, SECRET_KEY, algorithms=[ALGORITHM], issuer=ISSUER, audience=AUDIENCE,
            options={"require": ["sub", "iss", "aud", "iat", "exp"]},
        )
        subject = claims["sub"]
        if not isinstance(subject, str) or not subject.isascii() or not subject.isdecimal() or len(subject) > 18:
            raise ValueError("Invalid subject")
        user = db.get(models.User, int(subject))
    except (jwt.InvalidTokenError, ValueError):
        raise unauthorized() from None
    if not user or not user.is_active:
        raise unauthorized()
    return user
