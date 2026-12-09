"""Дерекқордың интеграциялық тесттері: CRUD және транзакция."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, func, select
from app.db import engine
from app.models import FieldPlot, Sensor, User
from app.seed import seed


@pytest.fixture(scope="module", autouse=True)
def database():
    seed()


def count(db, model=FieldPlot):
    return db.exec(select(func.count()).select_from(model)).one()


def field(**over):
    return FieldPlot(**{"owner_id": 1, "name": "ДБ тесті", "area": 10, "crop_id": 1, **over})


def test_connection_and_foreign_keys_enabled():
    with engine.connect() as c:
        assert c.execute(text("SELECT 1")).scalar() == 1
        assert c.execute(text("PRAGMA foreign_keys")).scalar() == 1


def test_insert_read_update_delete():
    with Session(engine) as db:
        f = field()
        db.add(f)
        db.commit()
        fid = f.id
    with Session(engine) as db:
        assert db.get(FieldPlot, fid).name == "ДБ тесті"
        db.get(FieldPlot, fid).area = 25
        db.commit()
    with Session(engine) as db:
        assert db.get(FieldPlot, fid).area == 25
        db.delete(db.get(FieldPlot, fid))
        db.commit()
    with Session(engine) as db:
        assert db.get(FieldPlot, fid) is None


@pytest.mark.parametrize("bad, message", [({"name": None}, "NOT NULL"), ({"area": -5}, "CHECK"), ({"crop_id": 999}, "FOREIGN KEY")])
def test_failed_transaction_is_rolled_back(bad, message):
    with Session(engine) as db:
        before = count(db)
        db.add(field())          # дұрыс жазба
        db.add(field(**bad))     # қате жазба: бүкіл транзакция қайтуы тиіс
        with pytest.raises(IntegrityError, match=message):
            db.commit()
        db.rollback()
        assert count(db) == before


def test_unique_email():
    with Session(engine) as db:
        db.add(User(name="x", email="admin@agro.kz", password_hash="x$x"))
        with pytest.raises(IntegrityError, match="UNIQUE"):
            db.commit()


def test_delete_field_cascades_to_sensors():
    with Session(engine) as db:
        f = field()
        db.add(f)
        db.flush()
        db.add(Sensor(field_id=f.id, sensor_type="moisture", current_value=1, battery_level=50))
        db.commit()
        before = count(db, Sensor)
        db.delete(f)
        db.commit()
        assert count(db, Sensor) == before - 1
