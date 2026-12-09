"""Тарифтер мен функцияларға қолжетімділік."""
from datetime import datetime, timezone

_ALL = ["compare", "whatif", "ahp", "montecarlo", "topsis", "live_iot", "report_free", "api", "irrigation", "soil_lab", "rotation", "import"]


def _features(*off):
    return {f: f not in off for f in _ALL}


REPORT_PRICE = 1500
TRIAL_DAYS = 14
PLANS = {
    "free": dict(name="Бастау", rank=0, price_month=0, price_year=0, tagline="Өз алқаптарыңызда байқап көріңіз",
                 limits={"forecast_per_month": 5},
                 features=_features("compare", "whatif", "ahp", "montecarlo", "topsis", "live_iot", "report_free", "api", "irrigation"),
                 bullets=["Айына 5 өнімділік болжамы", "Дақылдардың WSM рейтингі", "Құралсыз топырақ талдауы", "Егіс айналымы және тарих импорты", "Сұраныс бойынша есеп — 1 500 ₸"]),
    "pro": dict(name="Фермер Pro", rank=1, price_month=9900, price_year=95000, tagline="Егіс жоспарлайтын шаруашылыққа арналған",
                limits={"forecast_per_month": 200}, features=_features("topsis", "api"),
                bullets=["Айына 200-ге дейін болжам", "Алқап бойынша дақылдарды салыстыру", "«Не болса» сценарийлері", "AHP және Монте-Карло", "Суару жоспарлағышы", "IoT-датчиктер", "Қосымша төлемсіз есептер"]),
    "enterprise": dict(name="Агрохолдинг", rank=2, price_month=49900, price_year=479000, tagline="Бірнеше шаруашылық пен команда үшін",
                       limits={"forecast_per_month": None}, features=_features(),
                       bullets=["Лимитсіз болжамдар", "Pro тарифіндегінің бәрі", "TOPSIS әдісі", "API арқылы интеграция", "Басым қолдау"]),
}
TITLES = {"compare": "Алқап бойынша дақылдарды салыстыру", "whatif": "«Не болса» сценарийлері", "ahp": "AHP критерий салмақтары",
          "montecarlo": "Монте-Карло симуляциясы", "topsis": "TOPSIS әдісі", "irrigation": "Суару жоспарлағышы"}


def month() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def used(u) -> int:
    return u.forecast_used if u.usage_month == month() else 0


def subscription(u) -> dict:
    p = PLANS[u.plan]
    return dict(plan=u.plan, plan_name=p["name"], billing=u.billing, status=u.status, expires_at=u.expires_at,
                trial_used=u.trial_used, forecast_used=used(u), forecast_limit=p["limits"]["forecast_per_month"], features=p["features"])


def locked(u, feature: str):
    """Қолжетімсіз болса — интерфейс ұсыныс көрсететін жауап, әйтпесе None."""
    if PLANS[u.plan]["features"][feature]:
        return None
    need = "enterprise" if feature == "topsis" else "pro"
    return dict(ok=False, locked=True, feature=feature, title=TITLES[feature], required=need, required_name=PLANS[need]["name"],
                message=f"«{TITLES[feature]}» {PLANS[need]['name']} тарифінде қолжетімді")
