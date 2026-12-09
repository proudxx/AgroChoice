"""SQLModel кестелері."""
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import CheckConstraint
from sqlmodel import Field, SQLModel


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    email: str = Field(unique=True, index=True)
    password_hash: str
    role: str = "user"
    plan: str = "free"
    billing: str = "month"
    status: str = "active"
    expires_at: Optional[str] = None
    trial_used: bool = False
    forecast_used: int = 0
    usage_month: str = ""


class AuthSession(SQLModel, table=True):
    token_hash: str = Field(primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    expires_at: float


class Crop(SQLModel, table=True):
    __table_args__ = (CheckConstraint("base_yield > 0"), CheckConstraint("price_per_ton > 0"))
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(unique=True)
    category: str
    water_req: float
    soil_ph_min: float
    soil_ph_max: float
    base_yield: float
    cost_per_ha: float
    price_per_ton: float
    growing_days: int


class FieldPlot(SQLModel, table=True):
    __tablename__ = "field"
    __table_args__ = (CheckConstraint("area > 0"), CheckConstraint("ph_level BETWEEN 3 AND 10"),
                      CheckConstraint("current_moisture BETWEEN 0 AND 100"))
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_id: int = Field(foreign_key="user.id", index=True)
    name: str
    area: float
    soil_type: str = "Қара топырақ"
    ph_level: float = 6.8
    fertility: str = "орташа"
    water_avail: str = "орташа"
    crop_id: int = Field(foreign_key="crop.id")
    prev_crop_id: Optional[int] = Field(default=None, foreign_key="crop.id")
    current_moisture: float = 35
    current_temp: float = 22


class Sensor(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    field_id: int = Field(foreign_key="field.id", ondelete="CASCADE", index=True)
    sensor_type: str
    current_value: float
    battery_level: int


class YieldRecord(SQLModel, table=True):
    """Модельді оқытатын өнімділік тарихы. owner_id бос болса — демо-жазба."""
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_id: Optional[int] = Field(default=None, foreign_key="user.id", index=True)
    crop_id: int = Field(foreign_key="crop.id")
    year: int
    moisture: float
    temp: float
    ph: float
    rain: float
    fert: float
    yield_t: float


class CalcHistory(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_id: int = Field(foreign_key="user.id", index=True)
    method: str
    summary: str
    created_at: str = Field(default_factory=now)


class SoilTest(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_id: int = Field(foreign_key="user.id", index=True)
    field_id: Optional[int] = Field(default=None, foreign_key="field.id", ondelete="SET NULL")
    date: str
    moisture_est: float
    moisture_lo: float
    moisture_hi: float
    fertility_score: int
    fertility_level: str
    ph_est: Optional[float] = None
    n_dose: int


class Payment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    owner_id: int = Field(foreign_key="user.id", index=True)
    kind: str
    description: str
    amount: float
    reference: str = Field(unique=True)
    status: str = "demo"
    created_at: str = Field(default_factory=now)
