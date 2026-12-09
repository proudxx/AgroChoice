"""Құпиясөз хэші (PBKDF2) және Bearer-сессиялар."""
import hashlib
import hmac
import os
import secrets
import time
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session
from .db import get_session
from .models import AuthSession, User

ITERATIONS = 600_000
TTL = 8 * 3600
bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    check = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS)
    return hmac.compare_digest(check.hex(), digest)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    db.add(AuthSession(token_hash=token_hash(token), user_id=user_id, expires_at=time.time() + TTL))
    db.commit()
    return token


def current_user(cred: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(get_session)) -> User:
    if cred:
        s = db.get(AuthSession, token_hash(cred.credentials))
        if s and s.expires_at > time.time():
            return db.get(User, s.user_id)
    raise HTTPException(401, "Жүйеге кіру қажет")


def admin_user(u: User = Depends(current_user)) -> User:
    if u.role != "admin":
        raise HTTPException(403, "Бұл әрекет тек әкімшіге қолжетімді")
    return u
