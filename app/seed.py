"""Демонстрациялық бастапқы деректер."""
import random
from sqlmodel import Session, select
from .db import engine, init_db
from .models import Crop, FieldPlot, Sensor, User, YieldRecord
from .security import hash_password
from .services.agro import agro_yield

CROPS = [("Жұмсақ бидай", "Дәнді", 3.0, 6.0, 7.5, 3.5, 150000, 120000, 100), ("Қатты бидай", "Дәнді", 3.2, 6.0, 7.5, 3.0, 165000, 150000, 110),
         ("Арпа", "Дәнді", 2.5, 6.5, 8.0, 2.8, 120000, 100000, 90), ("Жүгері", "Дәнді", 4.5, 5.5, 7.0, 6.5, 250000, 80000, 120),
         ("Күнбағыс", "Майлы", 4.0, 6.0, 7.2, 2.2, 160000, 180000, 110), ("Рапс", "Майлы", 4.2, 5.8, 7.0, 2.1, 180000, 160000, 105),
         ("Сұлы", "Дәнді", 2.8, 5.0, 6.5, 2.4, 110000, 90000, 95), ("Қарақұмық", "Жарма дақылдары", 2.2, 5.5, 6.8, 1.5, 130000, 200000, 85),
         ("Картоп", "Көкөністер", 5.0, 5.0, 6.0, 25.0, 400000, 150000, 90), ("Қант қызылшасы", "Техникалық", 4.8, 6.2, 7.5, 45.0, 450000, 25000, 150)]
KEYS = ["name", "category", "water_req", "soil_ph_min", "soil_ph_max", "base_yield", "cost_per_ha", "price_per_ton", "growing_days"]
FIELDS = [("Солтүстік алқап", 1200, "Қара топырақ", 6.5, "жоғары", "орташа", 1, 9, 45, 22, (88, 91)),
          ("Оңтүстік алқап", 850, "Қара қоңыр", 7.2, "орташа", "төмен", 3, 1, 32, 25.5, (64, 58)),
          ("Шығыс алқап", 600, "Сұр топырақ", 7.8, "төмен", "төмен", 5, 2, 28, 27, (41, 17)),
          ("Батыс алқап", 950, "Қара топырақ", 6.8, "жоғары", "жоғары", 2, 5, 50, 21, (77, 72))]


def seed_user_fields(db: Session, user_id: int):
    for name, area, soil, ph, fert, water, crop, prev, moist, temp, bat in FIELDS:
        f = FieldPlot(owner_id=user_id, name=name, area=area, soil_type=soil, ph_level=ph, fertility=fert, water_avail=water,
                      crop_id=crop, prev_crop_id=prev, current_moisture=moist, current_temp=temp)
        db.add(f)
        db.flush()
        db.add(Sensor(field_id=f.id, sensor_type="moisture", current_value=moist, battery_level=bat[0]))
        db.add(Sensor(field_id=f.id, sensor_type="temperature", current_value=temp, battery_level=bat[1]))


def seed():
    init_db()
    with Session(engine) as db:
        if db.exec(select(Crop)).first():
            return
        for row in CROPS:
            db.add(Crop(**dict(zip(KEYS, row))))
        db.flush()
        rnd = random.Random(42)
        for crop in db.exec(select(Crop)).all():
            for year in range(2016, 2026):
                for _ in range(4):
                    p = dict(moisture=rnd.gauss(38, 7), temp=rnd.gauss(20, 2.5), ph=rnd.gauss(6.7, .4), rain=rnd.uniform(180, 420), fert=rnd.uniform(15, 110))
                    y = agro_yield(crop, **p) * rnd.lognormvariate(0, .08)
                    db.add(YieldRecord(crop_id=crop.id, year=year, yield_t=round(y, 3), **{k: round(v, 2) for k, v in p.items()}))
        admin = User(name="Аскаров Данияр", email="admin@agro.kz", password_hash=hash_password("admin123"), role="admin")
        db.add(admin)
        db.flush()
        seed_user_fields(db, admin.id)
        db.commit()


if __name__ == "__main__":
    seed()
    print("Дерекқор дайын")
