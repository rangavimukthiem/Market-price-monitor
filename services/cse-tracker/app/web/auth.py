import secrets
from datetime import datetime

import base64
import hashlib
import os

try:
    import bcrypt
except (ImportError, OSError):  # Python builds without a compatible bcrypt wheel
    bcrypt = None
from fastapi import Depends, HTTPException, Request, status

from . import db


def hash_password(password: str) -> str:
    if len(password) < 12:
        raise ValueError("Password must be at least 12 characters")
    if bcrypt is not None:
        return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return "scrypt$" + base64.urlsafe_b64encode(salt + digest).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        if stored.startswith("scrypt$"):
            packed = base64.urlsafe_b64decode(stored.split("$", 1)[1].encode())
            salt, expected = packed[:16], packed[16:]
            actual = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
            return secrets.compare_digest(actual, expected)
        return bcrypt is not None and bcrypt.checkpw(password.encode(), stored.encode())
    except (ValueError, TypeError):
        return False


def csrf_token(request: Request) -> str:
    token = request.session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf"] = token
    return token


def check_csrf(request: Request, submitted: str):
    expected = request.session.get("csrf", "")
    if not expected or not secrets.compare_digest(expected, submitted or ""):
        raise HTTPException(status_code=403, detail="Invalid form token")


async def require_user(request: Request):
    telegram_id = request.session.get("telegram_id")
    if telegram_id is None:
        raise HTTPException(status_code=status.HTTP_303_SEE_OTHER, headers={"Location": "/login"})
    user = db.user_by_id(telegram_id)
    if not user or not user.get("active", 1):
        request.session.clear()
        raise HTTPException(status_code=401, detail="Account unavailable")
    return user


async def require_admin(user=Depends(require_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    return user
