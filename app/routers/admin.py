"""Әкімші әрекеттері (тек role=admin)."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select
from .. import schemas
from ..db import get_session
from ..models import Crop, User
from ..security import admin_user
from ..services import agro

router = APIRouter(prefix="/api/admin", tags=["Әкімші"], dependencies=[Depends(admin_user)])


@router.get("/users")
def users(db: Session = Depends(get_session)):
    return [dict(id=u.id, name=u.name, email=u.email, role=u.role, plan=u.plan) for u in db.exec(select(User)).all()]


@router.post("/crops", status_code=201)
def add_crop(data: schemas.CropCreate, db: Session = Depends(get_session)):
    crop = Crop(**data.model_dump())
    db.add(crop)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Мұндай дақыл бар")
    agro.reset_model()
    return dict(ok=True, id=crop.id)


@router.delete("/crops/{crop_id}", status_code=204)
def delete_crop(crop_id: int, db: Session = Depends(get_session)):
    crop = db.get(Crop, crop_id)
    if not crop:
        raise HTTPException(404, "Дақыл табылмады")
    db.delete(crop)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Дақыл алқаптарда немесе тарихта қолданылып тұр")
    agro.reset_model()
    return Response(status_code=204)
