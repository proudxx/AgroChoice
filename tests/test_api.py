"""API тесттері (TestClient, оқшауланған уақытша дерекқор — conftest.py)."""
import itertools
import pytest
from fastapi.testclient import TestClient
from app.main import app

_n = itertools.count()


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def user(client):
    r = client.post("/api/auth/register", json={"name": "Тест", "email": f"u{next(_n)}@t.kz", "password": "Secret123"}).json()
    return {"Authorization": "Bearer " + r["token"]}


def first_field(client, h):
    return client.get("/api/fields", headers=h).json()[0]


def pro(client, h):
    client.post("/api/subscription", json={"plan": "pro"}, headers=h)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_requires_auth(client):
    assert client.get("/api/fields").status_code == 401


def test_demo_login(client):
    assert client.post("/api/auth/login", json={"email": "admin@agro.kz", "password": "admin123"}).status_code == 200


def test_wrong_password(client):
    assert client.post("/api/auth/login", json={"email": "admin@agro.kz", "password": "nope"}).status_code == 401


def test_lock_after_five_failures(client):
    body = {"email": "ghost@t.kz", "password": "x"}
    codes = [client.post("/api/auth/login", json=body).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


@pytest.mark.parametrize("body", [{"name": "A", "email": "bad", "password": "Secret123"}, {"name": "A", "email": "a@b.kz", "password": "123"}])
def test_register_validation(client, body):
    assert client.post("/api/auth/register", json=body).status_code == 400


def test_duplicate_email(client):
    body = {"name": "A", "email": "admin@agro.kz", "password": "Secret123"}
    assert client.post("/api/auth/register", json=body).status_code == 409


def test_logout_invalidates_token(client, user):
    assert client.post("/api/auth/logout", headers=user).status_code == 200
    assert client.get("/api/fields", headers=user).status_code == 401


def test_password_change(client, user):
    assert client.post("/api/auth/password", json={"old_password": "bad", "new_password": "Newpass123"}, headers=user).status_code == 403
    r = client.post("/api/auth/password", json={"old_password": "Secret123", "new_password": "Newpass123"}, headers=user)
    assert r.status_code == 200 and client.get("/api/fields", headers=user).status_code == 401


def test_profile_update(client, user):
    r = client.patch("/api/auth/profile", json={"name": "Жаңа", "email": f"n{next(_n)}@t.kz"}, headers=user)
    assert r.json()["user"]["name"] == "Жаңа"


def test_field_crud(client, user):
    new = client.post("/api/fields", json={"name": "Сынақ", "area": 10, "crop_id": 1}, headers=user)
    assert new.status_code == 201
    fid = new.json()["id"]
    assert client.patch(f"/api/fields/{fid}", json={"area": 20}, headers=user).status_code == 200
    row = client.get("/api/fields?search=сынақ", headers=user).json()[0]
    assert row["area"] == 20 and row["name"] == "Сынақ"
    assert client.delete(f"/api/fields/{fid}", headers=user).status_code == 204
    assert client.delete(f"/api/fields/{fid}", headers=user).status_code == 404


@pytest.mark.parametrize("change", [{"area": -1}, {"ph_level": 15}, {"crop_id": 999}, {"name": None}])
def test_field_validation(client, user, change):
    fid = first_field(client, user)["id"]
    assert client.patch(f"/api/fields/{fid}", json=change, headers=user).status_code == 400


def test_foreign_field_hidden(client, user):
    admin = client.post("/api/auth/login", json={"email": "admin@agro.kz", "password": "admin123"}).json()["token"]
    other = first_field(client, {"Authorization": "Bearer " + admin})["id"]
    assert client.delete(f"/api/fields/{other}", headers=user).status_code == 404


def test_sorting(client, user):
    areas = [f["area"] for f in client.get("/api/fields?sort=area&desc=true", headers=user).json()]
    assert areas == sorted(areas, reverse=True)


def test_forecast_range_and_quota(client, user):
    body = {"field_id": first_field(client, user)["id"], "crop_id": 1}
    for _ in range(5):
        r = client.post("/api/forecast", json=body, headers=user).json()
        assert r["yield"]["p10"] <= r["yield"]["p50"] <= r["yield"]["p90"]
    assert client.post("/api/forecast", json=body, headers=user).json()["locked"] is True


def test_wsm_sorted(client, user):
    body = {"field_id": first_field(client, user)["id"], "weights": {"soil": 25, "water": 20, "window": 15, "econ": 25, "res": 15}}
    scores = [x["score"] for x in client.post("/api/analyze", json=body, headers=user).json()["results"]]
    assert len(scores) == 10 and scores == sorted(scores, reverse=True)


def test_pro_features_locked_then_open(client, user):
    m = {"matrix": [[1] * 5 for _ in range(5)]}
    assert client.post("/api/ahp", json=m, headers=user).json()["locked"] is True
    pro(client, user)
    r = client.post("/api/ahp", json=m, headers=user).json()
    assert r["weights"] == [0.2] * 5 and r["is_consistent"]


def test_bad_ahp_matrix(client, user):
    pro(client, user)
    assert client.post("/api/ahp", json={"matrix": [[1, 2], [2, 1]]}, headers=user).status_code == 400


def test_monte_carlo(client, user):
    pro(client, user)
    r = client.post("/api/montecarlo", json={"yield": 3, "price": 100000, "cost": 150000, "area": 100}, headers=user).json()
    assert r["iterations"] == 10000 and r["p5"] < r["median_profit"] < r["p95"]


def test_irrigation(client, user):
    pro(client, user)
    r = client.post("/api/irrigation", json={"moisture": 14, "tavg": 26}, headers=user).json()
    assert len(r["daily"]) == 14 and r["events"]


def test_soil_journal(client, user):
    r = client.post("/api/soil-tests", json={"touch": 1, "ball": 2, "trace": 1, "worms": 5, "field_id": first_field(client, user)["id"]}, headers=user)
    assert r.status_code == 201
    assert len(client.get("/api/soil-tests", headers=user).json()["rows"]) == 1


def test_rotation_excludes_same_crop(client, user):
    f = first_field(client, user)
    rows = client.get(f"/api/fields/{f['id']}/rotation", headers=user).json()["rows"]
    assert next(x for x in rows if x["crop_id"] == f["prev_crop_id"])["score"] == 0


def test_history_import(client, user):
    before = client.get("/api/bootstrap", headers=user).json()["model"]["n_train"]
    r = client.post("/api/history/import", json={"rows": [{"year": "2025", "crop": "Арпа", "yield": "2,7"}, {"year": "x"}]}, headers=user).json()
    assert (r["imported"], r["skipped"], r["model"]["n_train"]) == (1, 1, before + 1)
