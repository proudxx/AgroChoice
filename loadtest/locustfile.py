"""Locust сценарийі: виртуалды агрономның әдеттегі әрекеттері."""
import itertools
from locust import HttpUser, between, task

_n = itertools.count()


class Agronomist(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        r = self.client.post("/api/auth/login", json={"email": f"load{next(_n) % 100}@t.kz", "password": "LoadTest2026"})
        self.client.headers["Authorization"] = "Bearer " + r.json()["token"]
        self.field = self.client.get("/api/fields").json()[0]["id"]

    @task(3)
    def dashboard(self):
        self.client.get("/api/dashboard")

    @task(3)
    def fields(self):
        self.client.get("/api/fields")

    @task(2)
    def crops(self):
        self.client.get("/api/crops")

    @task(2)
    def forecast(self):
        self.client.post("/api/forecast", json={"field_id": self.field, "crop_id": 1})

    @task(1)
    def analyze(self):
        self.client.post("/api/analyze", json={"field_id": self.field, "weights": {"soil": 25, "water": 20, "window": 15, "econ": 25, "res": 15}})

    @task(1)
    def create_delete(self):
        r = self.client.post("/api/fields", json={"name": "Жүктеме", "area": 10, "crop_id": 1})
        if r.status_code == 201:
            self.client.delete(f"/api/fields/{r.json()['id']}", name="/api/fields/{id}")
