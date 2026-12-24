import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User

SECRET_KEY = os.getenv("SECRET_KEY", "").strip()
if not SECRET_KEY:
    SECRET_KEY = secrets.token_hex(32)
    print("WARNING: SECRET_KEY is not set. Using a random key, so everyone is logged out on every "
          "restart. Set SECRET_KEY in backend/.env (and on your host).")

ALGORITHM = "HS256"
TOKEN_DAYS = 7
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# hash used to keep login timing similar when the email does not exist
_DUMMY_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt()).decode()

# --- tiny login rate limiter: 5 failures per email per 10 minutes (in-memory, single process) ---
_FAILS: dict = {}
MAX_FAILS, WINDOW = 5, 600


def check_rate_limit(email: str):
    now = time.time()
    recent = [t for t in _FAILS.get(email, []) if now - t < WINDOW]
    if recent:
        _FAILS[email] = recent
    else:
        _FAILS.pop(email, None)
    if len(recent) >= MAX_FAILS:
        raise HTTPException(status_code=429, detail="Too many failed attempts. Try again in a few minutes.")


def record_failure(email: str):
    _FAILS.setdefault(email, []).append(time.time())


def clear_failures(email: str):
    _FAILS.pop(email, None)


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def validate_credentials(email: str, password: str):
    if not EMAIL_RE.match(email) or len(email) > 255:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    size = len((password or "").encode())
    if size < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")
    if size > 72:  # bcrypt only uses the first 72 bytes
        raise HTTPException(status_code=400, detail="Password must be at most 72 characters.")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def fake_verify(password: str):
    verify_password(password, _DUMMY_HASH)


def create_token(user_id: int) -> str:
    payload = {"sub": str(user_id), "exp": datetime.now(timezone.utc) + timedelta(days=TOKEN_DAYS)}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def optional_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    """Returns the logged-in user, or None for guests / invalid tokens."""
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization[7:].strip()
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
    return db.scalar(select(User).where(User.id == user_id))


def require_user(user=Depends(optional_user)):
    if user is None:
        raise HTTPException(status_code=401, detail="Please log in.")
    return user