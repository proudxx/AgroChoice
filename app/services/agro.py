"""Өнімділік моделі: Random Forest (scikit-learn)."""
import math
import threading
from functools import lru_cache
import numpy as np
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestRegressor
from sqlmodel import Session, func, or_, select
from ..models import Crop, YieldRecord

FEATURES = ["moisture", "temp", "ph", "rain", "fert"]
TITLES = {"moisture": "Топырақ ылғалдылығы", "temp": "Температура", "ph": "Қышқылдық (pH)", "rain": "Маусымдағы жауын-шашын", "fert": "Тыңайтқыштар"}
_cache: dict = {}
_lock = threading.Lock()


def agro_yield(c: Crop, moisture, temp, ph, rain, fert) -> float:
    """Демо-тарихты құруға арналған жеңілдетілген агрономиялық формула."""
    fm = math.exp(-(((moisture - (20 + 7 * c.water_req)) / 20) ** 2))
    ft = max(.4, 1 - ((temp - 21) / 14) ** 2)
    mid, half = (c.soil_ph_min + c.soil_ph_max) / 2, (c.soil_ph_max - c.soil_ph_min) / 2
    fph = 1 if abs(ph - mid) <= half else max(.4, 1 - .25 * (abs(ph - mid) - half))
    opt = 200 + 30 * c.water_req
    fr = max(.45, 1 - abs(rain - opt) / (opt * 1.5))
    return c.base_yield * (.45 + .55 * fm) * ft * fph * fr * (.85 + .15 * (1 - math.exp(-max(fert, 0) / 40)))


class Model:
    """Нысана — анықтамалық өнімділікке қатынас, сондықтан дақылдар бір модельде үйреседі."""

    def __init__(self, db: Session, user_id: int):
        crops = {c.id: c for c in db.exec(select(Crop)).all()}
        rows = db.exec(select(YieldRecord).where(or_(YieldRecord.owner_id.is_(None), YieldRecord.owner_id == user_id)).order_by(YieldRecord.id)).all()
        X = np.array([self.row(crops[r.crop_id], {k: getattr(r, k) for k in FEATURES}) for r in rows])
        y = np.array([r.yield_t / crops[r.crop_id].base_yield for r in rows])
        self.rf = RandomForestRegressor(n_estimators=150, min_samples_leaf=3, oob_score=True, random_state=42).fit(X, y)
        self.means = {k: float(np.mean([getattr(r, k) for r in rows])) for k in FEATURES}
        self.records, self.n_train = [r.model_copy() for r in rows], len(rows)
        self._trees = [t.tree_ for t in self.rf.estimators_]
        self._memo: dict = {}

    @staticmethod
    def row(c: Crop, p: dict):
        return [c.water_req, c.soil_ph_min, c.soil_ph_max] + [p[k] for k in FEATURES]

    def trees(self, c: Crop, p: dict) -> np.ndarray:
        """150 ағаштың болжамы; бірдей сұраныс қайта есептелмейді."""
        key = (c.base_yield, *self.row(c, p))
        if key not in self._memo:
            x = np.array([key[1:]], dtype=np.float32)
            if len(self._memo) > 5000:
                self._memo.clear()
            self._memo[key] = np.array([t.predict(x)[0, 0] for t in self._trees]) * c.base_yield
        return self._memo[key]

    def mean(self, c: Crop, p: dict) -> float:
        return float(self.trees(c, p).mean())

    def info(self) -> dict:
        return dict(n_train=self.n_train, oob_r2=round(float(self.rf.oob_score_), 3), trained_at="сервер іске қосылғанда")


def get_model(db: Session, user_id: int) -> Model:
    """Өз тарихы жоқ пайдаланушылар бір ортақ модельді пайдаланады."""
    own = db.exec(select(func.count()).select_from(YieldRecord).where(YieldRecord.owner_id == user_id)).one()
    key = (str(db.get_bind().url), user_id if own else None)
    if key not in _cache:
        with _lock:
            if key not in _cache:
                _cache[key] = Model(db, user_id)
    return _cache[key]


def reset_model():
    _cache.clear()


def clusters(fields) -> list[int]:
    if len(fields) < 3:
        return [0] * len(fields)
    return list(_kmeans(tuple((f.current_moisture, f.current_temp, f.ph_level * 5) for f in fields)))


@lru_cache(maxsize=512)
def _kmeans(points: tuple) -> tuple:
    return tuple(int(i) for i in KMeans(n_clusters=3, n_init=10, random_state=42).fit_predict(np.array(points)))


def params(field, p) -> dict:
    """Берілмеген параметрлер алқап картасынан алынады."""
    return dict(moisture=field.current_moisture if p.moisture is None else p.moisture,
                temp=field.current_temp if p.temp is None else p.temp,
                ph=field.ph_level if p.ph is None else p.ph, rain=p.rain, fert=p.fert)


def forecast(model: Model, field, crop: Crop, p, year: int) -> dict:
    env = params(field, p)
    price = crop.price_per_ton if p.price is None else p.price
    cost = crop.cost_per_ha if p.cost is None else p.cost
    trees = model.trees(crop, env)
    mean = float(trees.mean())
    p10, p50, p90 = (round(float(v), 2) for v in np.percentile(trees, [10, 50, 90]))
    counts, edges = np.histogram(trees, bins=14)
    profit = lambda v: round((v * price - cost) * field.area)
    influence = [dict(key=k, title=TITLES[k], value=env[k], delta=round(mean - model.mean(crop, {**env, k: model.means[k]}), 3)) for k in FEATURES]
    history = []
    for yr in sorted({r.year for r in model.records if r.crop_id == crop.id})[-10:]:
        v = [r.yield_t for r in model.records if r.crop_id == crop.id and r.year == yr]
        history.append(dict(year=yr, y=round(float(np.mean(v)), 2), lo=round(min(v), 2), hi=round(max(v), 2)))
    vs = round((mean / crop.base_yield - 1) * 100, 1)
    text = [f"«{field.name}» алқабындағы {crop.name} дақылының медианалық өнімділігі — {p50} т/га; ағаштардың 80%-ы {p10}–{p90} т/га аралығында."]
    if abs(vs) >= 3:
        text.append(f"Бұл анықтамалық өнімділіктен ({crop.base_yield} т/га) {abs(vs)}% {'жоғары' if vs > 0 else 'төмен'}.")
    top = max(influence, key=lambda i: abs(i["delta"]))
    if abs(top["delta"]) > .02:
        text.append(f"Ең көп әсер ететін фактор — «{top['title'].lower()}»: шамамен {abs(top['delta']):.2f} т/га {'қосады' if top['delta'] > 0 else 'азайтады'}.")
    if profit(p10) < 0:
        text.append("Қолайсыз сценарийде (P10) пайда теріс — шығындар мен сату бағасын тексеріңіз.")
    text.append("Модель демонстрациялық тарихта оқытылған; нәтиже агроном кеңесін алмастырмайды.")
    return dict(field=dict(id=field.id, name=field.name, area=field.area),
                crop=dict(id=crop.id, name=crop.name, base_yield=crop.base_yield, water_req=crop.water_req, ph_min=crop.soil_ph_min, ph_max=crop.soil_ph_max),
                params=env, price=price, cost=cost, **{"yield": dict(mean=round(mean, 2), p10=p10, p50=p50, p90=p90)},
                dist=dict(counts=counts.tolist(), edges=[round(float(e), 3) for e in edges]),
                total_t=dict(p10=round(p10 * field.area), p50=round(p50 * field.area), p90=round(p90 * field.area)),
                profit=dict(p10=profit(p10), p50=profit(p50), p90=profit(p90), per_ha=round(mean * price - cost)),
                vs_base=vs, influence=influence, history=history, field_history=[], forecast_year=year, model=model.info(), explain=text)
