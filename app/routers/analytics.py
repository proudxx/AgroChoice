"""Болжам, шешім қабылдау, топырақ, суару, айналым."""
from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select
from .. import plans, schemas
from ..db import get_session
from ..models import CalcHistory, Crop, SoilTest, User
from ..security import current_user
from ..services import agro, decision, field_tools
from .farm import need_crop, own_field

router = APIRouter(prefix="/api", tags=["Аналитика"])


def _forecast(db, u, data: schemas.Forecast):
    return agro.forecast(agro.get_model(db, u.id), own_field(db, u, data.field_id), need_crop(db, data.crop_id), data, date.today().year)


@router.post("/forecast")
def forecast(data: schemas.Forecast, u: User = Depends(current_user), db: Session = Depends(get_session)):
    limit, used = plans.PLANS[u.plan]["limits"]["forecast_per_month"], plans.used(u)
    if limit is not None and used >= limit:
        return dict(ok=False, locked=True, feature="forecast_quota", required="pro", required_name="Фермер Pro", used=used, limit=limit,
                    message=f"Айлық {limit} болжам лимиті таусылды")
    r = _forecast(db, u, data)
    u.forecast_used, u.usage_month = used + 1, plans.month()
    db.add(u)
    db.add(CalcHistory(owner_id=u.id, method="Болжам", summary=f"{r['field']['name']} · {r['crop']['name']}: {r['yield']['p50']} т/га"))
    db.commit()
    return dict(ok=True, subscription=plans.subscription(u), **r)


@router.post("/forecast/whatif")
def whatif(data: schemas.Forecast, u: User = Depends(current_user), db: Session = Depends(get_session)):
    return plans.locked(u, "whatif") or dict(ok=True, **_forecast(db, u, data))


@router.post("/forecast/compare")
def compare(data: schemas.Compare, u: User = Depends(current_user), db: Session = Depends(get_session)):
    if lock := plans.locked(u, "compare"):
        return lock
    f, model = own_field(db, u, data.field_id), agro.get_model(db, u.id)
    rows = []
    for c in db.exec(select(Crop)).all():
        r = agro.forecast(model, f, c, schemas.Params(rain=data.rain, fert=data.fert), date.today().year)
        ha = r["profit"]["per_ha"]
        rows.append(dict(crop_id=c.id, name=c.name, yield_p10=r["yield"]["p10"], yield_p90=r["yield"]["p90"], profit_ha=ha,
                         profit_total=round(ha * f.area), **{"yield": r["yield"]["mean"]}))
    return dict(ok=True, field=f.name, rows=sorted(rows, key=lambda x: -x["profit_ha"]))


@router.post("/analyze")
def analyze(data: schemas.Analyze, u: User = Depends(current_user), db: Session = Depends(get_session)):
    if data.method == "topsis" and (lock := plans.locked(u, "topsis")):
        return lock
    f, model = own_field(db, u, data.field_id), agro.get_model(db, u.id)
    rows = []
    for c in db.exec(select(Crop).order_by(Crop.id)).all():
        if data.crop_ids and c.id not in data.crop_ids:
            continue
        y = model.mean(c, agro.params(f, schemas.Params()))
        raw = decision.criteria_values(f, c, data.window, y)
        rows.append(dict(crop_id=c.id, name=c.name, raw=raw, pred_yield=round(y, 2), profit_ha=round(raw["econ"])))
    if len(rows) < 2:
        raise HTTPException(400, "Кемінде екі дақылды таңдаңыз")
    results = (decision.topsis if data.method == "topsis" else decision.wsm)(rows, data.weights)
    explain, sens = [], []
    if data.method == "wsm":
        top = results[0]
        best = max(top["contrib"], key=top["contrib"].get)
        explain = [f"«{top['name']}» бірінші орында: ең көп үлес қосқан критерий — «{decision.FULL[best].lower()}».",
                   f"Екінші орыннан айырмашылығы — {top['score'] - results[1]['score']:.1f} ұпай.",
                   "Бұл енгізілген деректер бойынша алдын ала баға, агрономиялық кепілдік емес."]
        sens = decision.sensitivity(rows, data.weights)
    db.add(CalcHistory(owner_id=u.id, method=data.method.upper(), summary=f"{f.name}: көшбасшы — {results[0]['name']}"))
    db.commit()
    return dict(ok=True, method=data.method, field=f.name, results=results, sensitivity=sens, explain=explain)


@router.post("/ahp")
def ahp(data: schemas.AHP, u: User = Depends(current_user)):
    if lock := plans.locked(u, "ahp"):
        return lock
    try:
        return decision.ahp(data.matrix)
    except ValueError:
        raise HTTPException(400, "Матрица 5×5, оң және кері симметриялы болуы керек")


@router.post("/montecarlo")
def montecarlo(data: schemas.MonteCarlo, u: User = Depends(current_user)):
    return plans.locked(u, "montecarlo") or decision.monte_carlo(data)


@router.post("/soil-tests", status_code=201)
def soil_create(answers: dict, u: User = Depends(current_user), db: Session = Depends(get_session)):
    try:
        r = field_tools.soil_assess(answers)
        fid = int(answers.get("field_id") or 0)
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))
    f = own_field(db, u, fid) if fid else None
    ph_used = r["ph"]["est"] or (f.ph_level if f else 6.8)
    pred = 0
    if f:
        env = dict(moisture=r["moisture"]["est"], temp=f.current_temp, ph=ph_used, rain=300, fert=60)
        pred = round(agro.get_model(db, u.id).mean(db.get(Crop, f.crop_id), env), 2)
    dose = round(min(220, max(0, (25 * pred - r["fertility"]["score"] * .6) / .6)))
    db.add(SoilTest(owner_id=u.id, field_id=f.id if f else None, date=date.today().isoformat(), moisture_est=r["moisture"]["est"],
                    moisture_lo=r["moisture"]["lo"], moisture_hi=r["moisture"]["hi"], fertility_score=r["fertility"]["score"],
                    fertility_level=r["fertility"]["level"], ph_est=r["ph"]["est"], n_dose=dose))
    db.commit()
    r["ph"]["used"] = ph_used
    explain = [f"Ылғалдылық шамамен {r['moisture']['est']}% (ықтимал ауқым {r['moisture']['lo']}–{r['moisture']['hi']}%).",
               f"Құнарлылық — {r['fertility']['level']} ({r['fertility']['score']}/100).",
               f"Бағдарлық азот мөлшері ≈ {dose} кг/га.",
               "Далалық баға зертханалық талдауды алмастырмайды."]
    return dict(ok=True, n_dose=dose, pred_yield=pred, explain=explain, **r)


@router.get("/soil-tests")
def soil_list(u: User = Depends(current_user), db: Session = Depends(get_session)):
    names = {}
    rows = []
    for t in db.exec(select(SoilTest).where(SoilTest.owner_id == u.id).order_by(SoilTest.id.desc()).limit(10)).all():
        if t.field_id and t.field_id not in names:
            names[t.field_id] = own_field(db, u, t.field_id).name
        rows.append({**t.model_dump(), "field_name": names.get(t.field_id)})
    return dict(ok=True, rows=rows)


@router.post("/irrigation")
def irrigation(data: schemas.Irrigation, u: User = Depends(current_user)):
    return plans.locked(u, "irrigation") or field_tools.irrigation(data)


@router.get("/fields/{field_id}/rotation")
def rotation(field_id: int, u: User = Depends(current_user), db: Session = Depends(get_session)):
    f, model = own_field(db, u, field_id), agro.get_model(db, u.id)
    prev = db.get(Crop, f.prev_crop_id) if f.prev_crop_id else None
    rows = field_tools.rotation(prev, db.exec(select(Crop)).all(), lambda c: model.mean(c, agro.params(f, schemas.Params())))
    return dict(ok=True, field=f.name, prev=dict(name=prev.name, category=prev.category) if prev else None, rows=rows)
