"""Шешім қабылдау әдістері: WSM, TOPSIS, AHP, Монте-Карло."""
import math
import numpy as np

CRITERIA = [("soil", True), ("water", True), ("window", True), ("econ", True), ("res", False)]
FULL = {"soil": "Топыраққа сәйкестік", "water": "Су ресурстарына сәйкестік", "window": "Вегетациялық кезеңге сәйкестік",
        "econ": "Экономикалық тиімділік", "res": "Ресурстық жүктеме және шығындар"}
SOIL = {"Қара топырақ": {"Дәнді": 1, "Майлы": .9, "Жарма дақылдары": .8, "Көкөністер": .9, "Техникалық": .9},
        "Қара қоңыр": {"Дәнді": .85, "Майлы": .8, "Жарма дақылдары": .7, "Көкөністер": .6, "Техникалық": .6},
        "Сұр топырақ": {"Дәнді": .65, "Майлы": .7, "Жарма дақылдары": .55, "Көкөністер": .5, "Техникалық": .5}}
WATER = {"төмен": .25, "орташа": .55, "жоғары": .9}


def criteria_values(field, c, window: int, y: float) -> dict:
    ph = field.ph_level
    d = 0 if c.soil_ph_min <= ph <= c.soil_ph_max else min(abs(ph - c.soil_ph_min), abs(ph - c.soil_ph_max))
    soil = .7 * max(0, 1 - .4 * d) + .3 * SOIL.get(field.soil_type, {}).get(c.category, .6)
    gap = min(1, max(0, (c.water_req - 2) / 3.2)) - WATER.get(field.water_avail, .55)
    water = max(0, 1 - (gap if gap > 0 else -gap * .5))
    base = {"Дәнді": 5, "Майлы": 6, "Жарма дақылдары": 5, "Көкөністер": 7, "Техникалық": 6}.get(c.category, 5)
    season = min(1, window * max(0, field.current_temp - base) / (c.growing_days * max(2, 21 - base)))
    return dict(soil=soil, water=water, window=season, econ=y * c.price_per_ton - c.cost_per_ha, res=c.cost_per_ha)


def _weights(w: dict) -> dict:
    w = {k: max(0.0, float(w.get(k, 0))) for k, _ in CRITERIA}
    total = sum(w.values())
    return {k: (v / total if total else .2) for k, v in w.items()}


def _ranked(rows):
    rows.sort(key=lambda r: -r["score"])
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return rows


def wsm(rows: list[dict], weights: dict) -> list[dict]:
    w = _weights(weights)
    norm = {}
    for k, is_max in CRITERIA:
        v = [r["raw"][k] for r in rows]
        lo, hi = min(v), max(v)
        norm[k] = [1.0 if hi - lo < 1e-12 else ((x - lo) if is_max else (hi - x)) / (hi - lo) for x in v]
    out = []
    for i, r in enumerate(rows):
        contrib = {k: w[k] * norm[k][i] for k, _ in CRITERIA}
        out.append({**r, "norm": {k: norm[k][i] for k, _ in CRITERIA}, "contrib": contrib, "score": round(sum(contrib.values()) * 100, 2)})
    return _ranked(out)


def topsis(rows: list[dict], weights: dict) -> list[dict]:
    w = _weights(weights)
    m = np.array([[r["raw"][k] for k, _ in CRITERIA] for r in rows], float)
    den = np.linalg.norm(m, axis=0)
    v = m / np.where(den == 0, 1, den) * np.array([w[k] for k, _ in CRITERIA])
    is_max = np.array([x for _, x in CRITERIA])
    best = np.where(is_max, v.max(0), v.min(0))
    worst = np.where(is_max, v.min(0), v.max(0))
    db, dw = np.linalg.norm(v - best, axis=1), np.linalg.norm(v - worst, axis=1)
    return _ranked([{**r, "norm": {}, "contrib": {}, "score": round(float(dw[i] / ((db[i] + dw[i]) or 1)) * 100, 2)} for i, r in enumerate(rows)])


def sensitivity(rows: list[dict], weights: dict) -> list[dict]:
    leader = wsm(rows, weights)[0]["crop_id"]
    out = []
    for k, _ in CRITERIA:
        first, alt = None, None
        for i in range(61):
            m = round(.05 * i, 2)
            top = wsm(rows, {**weights, k: weights.get(k, 0) * m})[0]
            if top["crop_id"] != leader:
                first, alt = m, top["name"]
                break
        out.append(dict(key=k, title=FULL[k], stable=first is None, range=[0, 3 if first is None else max(0, round(first - .05, 2))], alt_leader=alt))
    return out


def ahp(matrix: list[list[float]]) -> dict:
    m = np.array(matrix, float)
    if m.shape != (5, 5) or (m <= 0).any() or not np.allclose(m * m.T, 1, atol=1e-6):
        raise ValueError("Матрица 5×5, оң және кері симметриялы болуы керек")
    v = np.full(5, .2)
    for _ in range(100):
        v = m @ v
        v /= v.sum()
    lam = float(np.mean(m @ v / v))
    ci = (lam - 5) / 4
    cr = ci / 1.12
    return dict(ok=True, weights=[round(float(x), 4) for x in v], lambda_max=round(lam, 4), ci=round(ci, 4), cr=round(cr, 4),
                is_consistent=bool(cr < .1), keys=[k for k, _ in CRITERIA])


def monte_carlo(p, n: int = 10000) -> dict:
    rng = np.random.default_rng(42)
    rho = p.rho / 100
    sy, sp = math.sqrt(math.log(1 + (p.y_cv / 100) ** 2)), math.sqrt(math.log(1 + (p.p_cv / 100) ** 2))
    z1, z2, z3 = rng.standard_normal((3, n))
    y = np.exp(math.log(p.yield_) - sy * sy / 2 + sy * (math.sqrt(1 - rho * rho) * z1 + rho * z2))
    price = np.exp(math.log(p.price) - sp * sp / 2 + sp * z2)
    cost = np.maximum(0, p.cost * (1 + z3 * .05))
    a = (y * price - cost) * p.area
    counts, edges = np.histogram(a, bins=24)
    p5, p95 = (float(x) for x in np.percentile(a, [5, 95]))
    return dict(ok=True, iterations=n, mean_profit=float(a.mean()), median_profit=float(np.median(a)), p5=p5, p95=p95, var_95=p5,
                prob_loss_percent=float((a < 0).mean() * 100), roi_percent=float(a.mean() / (p.cost * p.area) * 100) if p.cost else 0,
                min_profit=float(a.min()), max_profit=float(a.max()), rho=rho, hist=dict(counts=counts.tolist(), edges=edges.tolist()))
