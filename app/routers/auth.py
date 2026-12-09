"""Тіркелу, кіру, профиль, құпиясөз."""
import logging
import time
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlmodel import Session, delete, select
from .. import schemas, security
from ..db import get_session
from ..models import AuthSession, User
from ..seed import seed_user_fields

router = APIRouter(prefix="/api/auth", tags=["Авторизация"])
_fails: dict[str, list[float]] = {}
log = logging.getLogger("agrochoice.auth")
WINDOW, LIMIT = 300, 5


def public(u: User) -> dict:
    return dict(id=u.id, name=u.name, email=u.email, role=u.role)


@router.post("/register", status_code=201)
def register(data: schemas.Register, db: Session = Depends(get_session)):
    email = data.email.lower()
    if db.exec(select(User).where(User.email == email)).first():
        raise HTTPException(409, "Бұл электрондық пошта тіркелген")
    u = User(name=data.name, email=email, password_hash=security.hash_password(data.password))
    db.add(u)
    db.flush()
    seed_user_fields(db, u.id)
    db.commit()
    log.info("register user_id=%s", u.id)
    return dict(ok=True, user=public(u), token=security.create_session(db, u.id))


@router.post("/login")
def login(data: schemas.Login, db: Session = Depends(get_session)):
    email = data.email.lower()
    recent = [t for t in _fails.get(email, []) if time.time() - t < WINDOW]
    if len(recent) >= LIMIT:
        log.warning("login blocked: too many attempts")
        raise HTTPException(429, "Тым көп қате әрекет. 5 минуттан кейін қайталаңыз")
    u = db.exec(select(User).where(User.email == email)).first()
    if not u or not security.verify_password(data.password, u.password_hash):
        _fails[email] = recent + [time.time()]
        log.warning("login failed attempt=%s", len(recent) + 1)
        raise HTTPException(401, "Пошта немесе құпиясөз қате")
    _fails.pop(email, None)
    log.info("login ok user_id=%s", u.id)
    return dict(ok=True, user=public(u), token=security.create_session(db, u.id))


@router.post("/logout")
def logout(cred: HTTPAuthorizationCredentials = Depends(security.bearer), db: Session = Depends(get_session),
           _: User = Depends(security.current_user)):
    db.delete(db.get(AuthSession, security.token_hash(cred.credentials)))
    db.commit()
    return dict(ok=True)


@router.patch("/profile")
def profile(data: schemas.ProfileUpdate, u: User = Depends(security.current_user), db: Session = Depends(get_session)):
    email = data.email.lower()
    if db.exec(select(User).where(User.email == email, User.id != u.id)).first():
        raise HTTPException(409, "Бұл электрондық пошта тіркелген")
    u.name, u.email = data.name, email
    db.add(u)
    db.commit()
    return dict(ok=True, user=public(u))


@router.post("/password")
def password(data: schemas.PasswordChange, u: User = Depends(security.current_user), db: Session = Depends(get_session)):
    if not security.verify_password(data.old_password, u.password_hash):
        raise HTTPException(403, "Ағымдағы құпиясөз қате")
    u.password_hash = security.hash_password(data.new_password)
    db.add(u)
    db.exec(delete(AuthSession).where(AuthSession.user_id == u.id))
    db.commit()
    return dict(ok=True, token=security.create_session(db, u.id))
