"""Тарифтер және демо-төлемдер (нақты ақша алынбайды)."""
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends
from sqlmodel import Session, select
from .. import plans, schemas
from ..db import get_session
from ..models import Payment, User
from ..security import current_user
from ..services import agro

router = APIRouter(prefix="/api", tags=["Тарифтер"])


def _pay(db, u, kind, description, amount) -> str:
    ref = "DEMO-" + secrets.token_hex(4).upper()
    db.add(Payment(owner_id=u.id, kind=kind, description=description, amount=amount, reference=ref))
    return ref


def _until(days: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def _save(db, u):
    db.add(u)
    db.commit()
    return dict(ok=True, subscription=plans.subscription(u))


@router.get("/bootstrap")
def bootstrap(u: User = Depends(current_user), db: Session = Depends(get_session)):
    return dict(ok=True, user=dict(id=u.id, name=u.name, email=u.email), subscription=plans.subscription(u), plans=plans.PLANS,
                report_price=plans.REPORT_PRICE, trial_days=plans.TRIAL_DAYS, model=agro.get_model(db, u.id).info())


@router.get("/billing")
def billing(u: User = Depends(current_user), db: Session = Depends(get_session)):
    rows = db.exec(select(Payment).where(Payment.owner_id == u.id).order_by(Payment.id.desc())).all()
    return dict(ok=True, payments=[p.model_dump() for p in rows], subscription=plans.subscription(u))


@router.post("/subscription")
def subscribe(data: schemas.Subscribe, u: User = Depends(current_user), db: Session = Depends(get_session)):
    p = plans.PLANS[data.plan]
    u.plan, u.billing, u.status, u.expires_at = data.plan, data.billing, "active", _until(365 if data.billing == "year" else 30)
    ref = _pay(db, u, "subscription", f"«{p['name']}» тарифі", p["price_year" if data.billing == "year" else "price_month"])
    return {**_save(db, u), "payment": dict(reference=ref)}


@router.post("/subscription/trial")
def trial(u: User = Depends(current_user), db: Session = Depends(get_session)):
    if u.trial_used:
        return dict(ok=False, error="Сынақ мерзімі қолданылып қойған")
    u.trial_used, u.plan, u.status, u.expires_at = True, "pro", "trial", _until(plans.TRIAL_DAYS)
    return _save(db, u)


@router.delete("/subscription")
def cancel(u: User = Depends(current_user), db: Session = Depends(get_session)):
    u.plan, u.status, u.expires_at = "free", "cancelled", None
    return _save(db, u)


@router.post("/reports")
def buy_report(data: schemas.ReportBuy, u: User = Depends(current_user), db: Session = Depends(get_session)):
    if plans.PLANS[u.plan]["features"]["report_free"]:
        return dict(ok=True, charged=0)
    _pay(db, u, "report", "Есеп: " + data.title, plans.REPORT_PRICE)
    db.commit()
    return dict(ok=True, charged=plans.REPORT_PRICE)
