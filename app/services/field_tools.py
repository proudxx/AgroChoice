"""Құралсыз топырақ бағасы, суару балансы, егіс айналымы."""


def _num(a: dict, key: str, lo=0.0, hi=1e6) -> float:
    try:
        v = float(a.get(key) or 0)
    except (TypeError, ValueError):
        return 0.0
    return min(hi, max(lo, v)) if v == v else 0.0


def soil_assess(a: dict) -> dict:
    moisture, src = None, None
    if any(a.get(k) is not None for k in ("touch", "ball", "trace")):
        moisture = 5 + 8 * _num(a, "touch", 0, 2) + 6 * _num(a, "ball", 0, 3) + 7 * _num(a, "trace", 0, 2)
        moisture = min(65, max(2, moisture + {"sand": -4, "clay": 6}.get(a.get("texture"), 0)))
        src = "сипап сезу тесті"
    wet, dry = _num(a, "scales_wet"), _num(a, "scales_dry")
    if dry > 0 and wet > dry:
        by_scales = min(60, (wet - dry) / dry * 100)
        moisture, src = (by_scales, "асүй таразысы") if moisture is None else ((moisture + by_scales) / 2, "сипап сезу + таразы")
    if moisture is None:
        raise ValueError("Кемінде бір ылғалдылық тестін орындаңыз")
    est = round(moisture, 1)
    score = int(min(100, min(40, _num(a, "worms", 0, 50) * 5) + {"fast": 25, "mid": 20, "slow": 12}.get(a.get("infil"), 0)
                    + {"dark": 20, "mid": 12, "light": 5}.get(a.get("color"), 0) + {"fresh": 10, "weak": 6, "sour": 2}.get(a.get("smell"), 0)
                    + {"soft": 10, "mid": 6, "bad": 2}.get(a.get("weeds"), 0)))
    level = "жоғары" if score >= 70 else "орташа" if score >= 45 else "төмен"
    ph, ph_src = None, None
    if _num(a, "ph_strip"):
        ph, ph_src = round(_num(a, "ph_strip", 4, 9), 1), "индикатор жолағы"
    elif a.get("vinegar") in ("strong", "weak", "none"):
        ph, ph_src = {"strong": 7.6, "weak": 7.2, "none": 6.4}[a["vinegar"]], "сірке суы тесті"
    return dict(moisture=dict(est=est, lo=max(2, round(est - 9)), hi=min(65, round(est + 9)), src=src),
                fertility=dict(score=score, level=level), ph=dict(est=ph, src=ph_src))


def irrigation(p) -> dict:
    fc = {"sand": 12, "loam": 24, "clay": 30}[p.texture]
    wp, root = fc * .5, 300
    taw = (fc - wp) / 100 * root
    threshold = .55 * taw
    storage = min(taw, max(0, (p.moisture - wp) / 100 * root))
    kc = .35 if p.phase < .15 else .95 if p.phase < .6 else .8 if p.phase < .85 else .6
    etc = kc * (.8 + .12 * p.tavg)
    daily, events, stress = [], [], False
    for i in range(14):
        rain = max(0, p.rain[i]) if i < len(p.rain) else 0
        storage = min(taw, storage + rain) - etc
        stress = stress or storage <= 0
        if storage <= threshold:
            dose = max(0, round(.9 * taw - storage, 1))
            events.append(dict(day=i + 1, dose_mm=dose, dose_m3=round(dose * 10)))
            storage = .9 * taw
        daily.append(dict(day=i + 1, rain=round(rain, 1), etc=round(etc, 1), storage=round(max(0, storage), 1)))
    first = events[0] if events else None
    advice = ["Алдағы екі аптада суару қажет емес." if not first else "Суару бүгін-ақ қажет." if first["day"] <= 1 else f"Суару шамамен {first['day']}-күні қажет болады."]
    if p.texture == "sand":
        advice.append("Құмды топырақ ылғалды нашар ұстайды: жиірек әрі аз мөлшермен суарыңыз.")
    return dict(ok=True, fc=fc, wp=wp, taw=round(taw, 1), threshold=round(threshold, 1), storage=round(storage, 1),
                depletion_pct=min(100, round((1 - storage / taw) * 100)), kc=kc, etc=round(etc, 2), events=events, daily=daily,
                stress=stress, advice=advice, irrigate_now=bool(first and first["day"] <= 1), first_event=first)


def rotation(prev, crops, predict) -> list[dict]:
    heavy = {"Жүгері", "Қант қызылшасы", "Күнбағыс"}
    rows = []
    for c in crops:
        score, reasons = 72, []
        if prev:
            if c.id == prev.id:
                score, reasons = 0, ["сол дақыл: аурулар мен зиянкестер жиналады"]
            elif c.category == prev.category:
                score, reasons = 35, [f"сол топ («{prev.category}»): фитосанитарлық үзіліс жеткіліксіз"]
            elif prev.name in heavy:
                score, reasons = 80, ["көлемді дақылдан кейін арамшөп аз"]
        y = predict(c)
        if score:
            score = round(min(100, max(0, (score - 50) * min(1.15, max(.35, y / c.base_yield)) + 50)))
        rows.append(dict(crop_id=c.id, name=c.name, score=score, reasons=reasons, pred_yield=round(y, 2),
                         profit_ha=round(y * c.price_per_ton - c.cost_per_ha), n_credit=0))
    return sorted(rows, key=lambda r: -r["score"])
