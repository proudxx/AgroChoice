"""Алқаптар (CRUD), дақылдар, датчиктер, шолу, тарих импорты."""
import math
import random
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session, select
from .. import plans, schemas
from ..db import get_session
from ..models import CalcHistory, Crop, FieldPlot, Sensor, User, YieldRecord
from ..security import current_user
from ..services import agro

router = APIRouter(prefix="/api", tags=["Шаруашылық"])


def own_field(db: Session, u: User, field_id: int) -> FieldPlot:
    f = db.get(FieldPlot, field_id)
    if not f or f.owner_id != u.id:
        raise HTTPException(404, "Алқап табылмады")
    return f


def need_crop(db: Session, crop_id: int) -> Crop:
    c = db.get(Crop, crop_id)
    if not c:
        raise HTTPException(400, "Мұндай дақыл жоқ")
    return c


def field_rows(db: Session, u: User) -> list[dict]:
    fields = db.exec(select(FieldPlot).where(FieldPlot.owner_id == u.id).order_by(FieldPlot.id)).all()
    crops = {c.id: c for c in db.exec(select(Crop)).all()}
    model = agro.get_model(db, u.id)
    out = []
    for f, cl in zip(fields, agro.clusters(fields)):
        y = model.mean(crops[f.crop_id], agro.params(f, schemas.Params()))
        out.append({**f.model_dump(), "crop_name": crops[f.crop_id].name, "cluster_id": cl, "predicted_yield": round(y, 2),
                    "prev_crop_name": crops[f.prev_crop_id].name if f.prev_crop_id else None})
    return out


@router.get("/fields")
def list_fields(search: str = "", sort: Literal["id", "name", "area", "current_moisture", "predicted_yield"] = "id",
                desc: bool = False, u: User = Depends(current_user), db: Session = Depends(get_session)):
    rows = [r for r in field_rows(db, u) if search.casefold() in (r["name"] + " " + r["crop_name"]).casefold()]
    return sorted(rows, key=lambda r: r[sort], reverse=desc)


@router.post("/fields", status_code=201)
def create_field(data: schemas.FieldCreate, u: User = Depends(current_user), db: Session = Depends(get_session)):
    need_crop(db, data.crop_id)
    f = FieldPlot(owner_id=u.id, **data.model_dump())
    db.add(f)
    db.commit()
    return dict(ok=True, id=f.id)


@router.get("/fields/{field_id}")
def read_field(field_id: int, u: User = Depends(current_user), db: Session = Depends(get_session)):
    return own_field(db, u, field_id)


@router.put("/fields/{field_id}")
def replace_field(field_id: int, data: schemas.FieldReplace, u: User = Depends(current_user), db: Session = Depends(get_session)):
    f = own_field(db, u, field_id)
    need_crop(db, data.crop_id)
    for k, v in data.model_dump().items():
        setattr(f, k, v)
    db.add(f)
    db.commit()
    return dict(ok=True, id=f.id)


@router.patch("/fields/{field_id}")
def update_field(field_id: int, data: schemas.FieldUpdate, u: User = Depends(current_user), db: Session = Depends(get_session)):
    f = own_field(db, u, field_id)
    changes = data.model_dump(exclude_unset=True)
    for k, v in changes.items():
        if v is None and k != "prev_crop_id":
            raise HTTPException(400, f"{k}: бос мән қабылданбайды")
        if k.endswith("crop_id") and v is not None:
            need_crop(db, v)
        setattr(f, k, v)
    db.add(f)
    db.commit()
    return dict(ok=True)


@router.delete("/fields/{field_id}", status_code=204)
def delete_field(field_id: int, u: User = Depends(current_user), db: Session = Depends(get_session)):
    f = own_field(db, u, field_id)
    if len(db.exec(select(FieldPlot.id).where(FieldPlot.owner_id == u.id)).all()) == 1:
        raise HTTPException(409, "Соңғы алқапты жоюға болмайды")
    db.delete(f)
    db.commit()
    return Response(status_code=204)


@router.get("/crops")
def crops(u: User = Depends(current_user), db: Session = Depends(get_session)):
    return db.exec(select(Crop).order_by(Crop.id)).all()


@router.get("/sensors")
def sensors(u: User = Depends(current_user), db: Session = Depends(get_session)):
    rows = db.exec(select(Sensor).join(FieldPlot).where(FieldPlot.owner_id == u.id)).all()
    live = plans.PLANS[u.plan]["features"]["live_iot"]
    out = [s.model_dump() for s in rows]
    if live:  # нақты құрылғы жоқ: көрсеткіш имитацияланады, дерекқор өзгермейді
        for s in out:
            s["current_value"] = round(s["current_value"] + random.uniform(-.25, .25), 2)
    return dict(live=live, sensors=out)


@router.get("/logistics")
def logistics(u: User = Depends(current_user)):
    return [dict(vehicle_name="John Deere 9R", vehicle_type="Трактор", status="Жолда", location_lat=51.16, location_lng=71.44, destination_lat=51.18, destination_lng=71.46, progress=.65),
            dict(vehicle_name="CLAAS Lexion", vehicle_type="Комбайн", status="Күтуде", location_lat=51.15, location_lng=71.42, destination_lat=51.15, destination_lng=71.42, progress=0)]


@router.get("/dashboard")
def dashboard(u: User = Depends(current_user), db: Session = Depends(get_session)):
    rows = field_rows(db, u)
    crops = {c.id: c for c in db.exec(select(Crop)).all()}
    share: dict[str, float] = {}
    harvest = profit = 0
    for f in rows:
        c = crops[f["crop_id"]]
        harvest += f["predicted_yield"] * f["area"]
        profit += (f["predicted_yield"] * c.price_per_ton - c.cost_per_ha) * f["area"]
        share[c.name] = share.get(c.name, 0) + f["area"]
    tele = [dict(ts=f"{(i + 8) % 24:02}:00", moisture=round(38 + 6 * math.sin((24 - i) / 4), 1), temp=round(20 + 7 * math.sin((18 - i) / 3.8), 1)) for i in range(24)]
    history = db.exec(select(CalcHistory).where(CalcHistory.owner_id == u.id).order_by(CalcHistory.id.desc()).limit(6)).all()
    return dict(total_area=sum(f["area"] for f in rows), fields=len(rows),
                avg_moisture=round(sum(f["current_moisture"] for f in rows) / len(rows), 1),
                sensors=len(sensors(u, db)["sensors"]), harvest_t=round(harvest), profit=round(profit),
                crop_share=[dict(name=k, area=v) for k, v in share.items()], telemetry=tele,
                history=[h.model_dump() for h in history], model=agro.get_model(db, u.id).info())


@router.post("/history/import")
def import_history(data: schemas.HistoryImport, u: User = Depends(current_user), db: Session = Depends(get_session)):
    crops = {c.name.casefold(): c for c in db.exec(select(Crop)).all()}
    defaults = dict(moisture=35, temp=22, ph=6.8, rain=300, fert=60)
    imported = skipped = 0
    for r in data.rows:
        try:
            num = lambda k, d: float(str(r.get(k) or d).replace(",", "."))
            year, y = int(num("year", 0)), num("yield", 0)
            env = {k: num(k, d) for k, d in defaults.items()}
            crop = crops[str(r.get("crop", "")).strip().casefold()]
            if not (1990 <= year <= 2100 and 0 < y < 200 and all(math.isfinite(v) for v in env.values())):
                raise ValueError
        except (ValueError, KeyError, OverflowError):
            skipped += 1
            continue
        db.add(YieldRecord(owner_id=u.id, crop_id=crop.id, year=year, yield_t=y, **env))
        imported += 1
    if not imported:
        return dict(ok=False, error="Жарамды жол жоқ: year, crop (анықтамалықтағы атау), yield бағандарын тексеріңіз")
    db.commit()
    agro.reset_model()
    return dict(ok=True, imported=imported, skipped=skipped, fields_created=0, crops_created=0, model=agro.get_model(db, u.id).info())
