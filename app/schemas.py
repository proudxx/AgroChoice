"""HTTP сұраныстарының тексеру схемалары (Pydantic)."""
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

COMMON = {"password1", "qwerty123", "admin123", "12345678a", "passw0rd", "qwerty12"}


def strong(v: str) -> str:
    if len(v) < 8 or not any(c.isalpha() for c in v) or not any(c.isdigit() for c in v):
        raise ValueError("кемінде 8 таңба, әріп пен сан болуы керек")
    if v.lower() in COMMON:
        raise ValueError("тым қарапайым құпиясөз")
    return v

EMAIL = r"^\S+@\S+\.\S+$"


class Strict(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True, allow_inf_nan=False)


class Register(Strict):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(pattern=EMAIL, max_length=120)
    password: str = Field(max_length=128)
    _strong = field_validator("password")(strong)


class Login(Strict):
    email: str = Field(max_length=120)
    password: str = Field(min_length=1, max_length=128)


class ProfileUpdate(Strict):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(pattern=EMAIL, max_length=120)


class PasswordChange(Strict):
    old_password: str = Field(max_length=128)
    new_password: str = Field(max_length=128)
    _strong = field_validator("new_password")(strong)


Level = Literal["төмен", "орташа", "жоғары"]


class FieldCreate(Strict):
    name: str = Field(min_length=1, max_length=60)
    area: float = Field(gt=0, le=100000)
    soil_type: Literal["Қара топырақ", "Қара қоңыр", "Сұр топырақ"] = "Қара топырақ"
    ph_level: float = Field(6.8, ge=3, le=10)
    fertility: Level = "орташа"
    water_avail: Level = "орташа"
    crop_id: int
    current_moisture: float = Field(35, ge=0, le=100)
    current_temp: float = Field(22, ge=-40, le=60)


class FieldUpdate(Strict):
    name: Optional[str] = Field(None, min_length=1, max_length=60)
    area: Optional[float] = Field(None, gt=0, le=100000)
    soil_type: Optional[Literal["Қара топырақ", "Қара қоңыр", "Сұр топырақ"]] = None
    ph_level: Optional[float] = Field(None, ge=3, le=10)
    fertility: Optional[Level] = None
    water_avail: Optional[Level] = None
    crop_id: Optional[int] = None
    prev_crop_id: Optional[int] = None
    current_moisture: Optional[float] = Field(None, ge=0, le=100)
    current_temp: Optional[float] = Field(None, ge=-40, le=60)


class Params(Strict):
    moisture: Optional[float] = Field(None, ge=0, le=100)
    temp: Optional[float] = Field(None, ge=-40, le=60)
    ph: Optional[float] = Field(None, ge=3, le=10)
    rain: float = Field(300, ge=0, le=2000)
    fert: float = Field(60, ge=0, le=500)
    price: Optional[float] = Field(None, ge=0, le=1e9)
    cost: Optional[float] = Field(None, ge=0, le=1e9)


class Forecast(Params):
    field_id: int
    crop_id: int


class Compare(Params):
    field_id: int


class Analyze(Strict):
    field_id: int
    method: Literal["wsm", "topsis"] = "wsm"
    crop_ids: list[int] = []
    window: int = Field(120, ge=30, le=365)
    weights: dict[str, float] = {}


class AHP(Strict):
    matrix: list[list[float]]


class MonteCarlo(Strict):
    model_config = ConfigDict(populate_by_name=True, allow_inf_nan=False)
    yield_: float = Field(alias="yield", gt=0, le=1000)
    price: float = Field(gt=0, le=1e9)
    cost: float = Field(ge=0, le=1e9)
    area: float = Field(gt=0, le=1e6)
    y_cv: float = Field(15, ge=0, le=100)
    p_cv: float = Field(10, ge=0, le=100)
    rho: float = Field(-30, ge=-95, le=95)


class Subscribe(Strict):
    plan: Literal["pro", "enterprise"]
    billing: Literal["month", "year"] = "month"


class ReportBuy(Strict):
    title: str = Field(max_length=200)


class Irrigation(Strict):
    moisture: float = Field(ge=0, le=100)
    texture: Literal["sand", "loam", "clay"] = "loam"
    phase: float = Field(0.4, ge=0, le=1)
    tavg: float = Field(22, ge=-10, le=50)
    rain: list[float] = []


class HistoryImport(Strict):
    rows: list[dict] = Field(max_length=5000)


class FieldReplace(FieldCreate):
    """PUT: барлық өрістер міндетті."""
    soil_type: Literal["Қара топырақ", "Қара қоңыр", "Сұр топырақ"]
    ph_level: float = Field(ge=3, le=10)
    fertility: Level
    water_avail: Level
    current_moisture: float = Field(ge=0, le=100)
    current_temp: float = Field(ge=-40, le=60)


class CropCreate(Strict):
    name: str = Field(min_length=1, max_length=60)
    category: Literal["Дәнді", "Майлы", "Жарма дақылдары", "Көкөністер", "Техникалық"]
    water_req: float = Field(gt=0, le=10)
    soil_ph_min: float = Field(ge=3, le=10)
    soil_ph_max: float = Field(ge=3, le=10)
    base_yield: float = Field(gt=0, le=200)
    cost_per_ha: float = Field(ge=0, le=1e9)
    price_per_ton: float = Field(gt=0, le=1e9)
    growing_days: int = Field(ge=30, le=365)
