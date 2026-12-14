from collections import OrderedDict, deque
from threading import Lock
from time import monotonic

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas
from app.auth import DUMMY_HASH, check_password, create_access_token, get_current_user, hash_password, unauthorized
from app.database import get_db

router = APIRouter(tags=["Authentication"])
# Lightweight per-process throttling for a small portfolio app.
attempts = OrderedDict()
attempts_lock = Lock()


def throttle(request: Request):
    key = request.client.host if request.client else "unknown"
    now = monotonic()
    with attempts_lock:
        recent = attempts.setdefault(key, deque())
        attempts.move_to_end(key)
        while len(attempts) > 4096:
            attempts.popitem(last=False)
        while recent and recent[0] <= now - 60:
            recent.popleft()
        if len(recent) >= 30:
            raise HTTPException(429, "Too many authentication attempts. Try again in one minute.", headers={"Retry-After": "60"})
        recent.append(now)


def matching_users(db: Session, email: str):
    return db.query(models.User).filter(func.lower(models.User.email) == email.strip().lower())


def find_user(db: Session, email: str):
    # Legacy databases could contain differently cased variants. Prefer exact
    # case for those accounts, and otherwise require an unambiguous match.
    matches = matching_users(db, email).limit(2).all()
    if len(matches) == 1:
        return matches[0]
    return db.query(models.User).filter(models.User.email == email.strip()).first()


@router.post("/register", response_model=schemas.UserOut, status_code=201, dependencies=[Depends(throttle)])
def register(payload: schemas.UserCreate, db: Session = Depends(get_db)):
    email = str(payload.email).lower()
    if matching_users(db, email).first():
        raise HTTPException(409, "Email already registered")
    user = models.User(email=email, hashed_password=hash_password(payload.password), is_active=True)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already registered") from None
    db.refresh(user)
    return user


@router.post("/login", response_model=schemas.Token, dependencies=[Depends(throttle)])
def login(response: Response, form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = find_user(db, form_data.username) if len(form_data.username) <= 255 else None
    verified, replacement = check_password(form_data.password, user.hashed_password if user else DUMMY_HASH)
    if not user or not verified or not user.is_active:
        raise unauthorized("Incorrect email or password")
    if replacement:
        user.hashed_password = replacement
        db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"access_token": create_access_token(str(user.id)), "token_type": "bearer"}


@router.get("/me", response_model=schemas.UserOut)
def me(current_user: models.User = Depends(get_current_user)):
    return current_user
