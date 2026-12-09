"""Қауіпсіздік сценарийлері."""
import logging
import pytest
from fastapi.testclient import TestClient
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def token(client, email, password):
    return {"Authorization": "Bearer " + client.post("/api/auth/login", json={"email": email, "password": password}).json()["token"]}


@pytest.fixture(scope="module")
def plain(client):
    r = client.post("/api/auth/register", json={"name": "Қарапайым", "email": "plain@t.kz", "password": "Plain2026", "role": "admin"})
    assert r.json()["user"]["role"] == "user"          # рөлді өзі тағайындай алмайды
    return {"Authorization": "Bearer " + r.json()["token"]}


def test_empty_password(client):
    assert client.post("/api/auth/login", json={"email": "admin@agro.kz", "password": ""}).status_code == 400


def test_wrong_login(client):
    r = client.post("/api/auth/login", json={"email": "nobody@t.kz", "password": "Whatever1"})
    assert r.status_code == 401 and "token" not in r.json()


@pytest.mark.parametrize("path", ["/api/fields", "/api/dashboard", "/api/billing", "/api/admin/users"])
def test_no_token(client, path):
    assert client.get(path).status_code == 401


def test_forged_token(client):
    assert client.get("/api/fields", headers={"Authorization": "Bearer forged"}).status_code == 401


def test_wrong_data_format(client, plain):
    assert client.post("/api/fields", json={"name": "x", "area": "көп", "crop_id": 1}, headers=plain).status_code == 400


def test_user_cannot_do_admin_actions(client, plain):
    assert client.get("/api/admin/users", headers=plain).status_code == 403
    assert client.delete("/api/admin/crops/1", headers=plain).status_code == 403


def test_admin_can(client):
    admin = token(client, "admin@agro.kz", "admin123")
    assert client.get("/api/admin/users", headers=admin).status_code == 200
    assert client.delete("/api/admin/crops/1", headers=admin).status_code == 409     # қолданыстағы дақыл


@pytest.mark.parametrize("password", ["123456", "password1", "aaaaaaaa"])
def test_weak_password_rejected(client, password):
    r = client.post("/api/auth/register", json={"name": "W", "email": "weak@t.kz", "password": password})
    assert r.status_code == 400


def test_error_does_not_echo_secret(client):
    r = client.post("/api/auth/register", json={"name": "W", "email": "bad", "password": "TopSecret42"})
    assert r.status_code == 400 and "TopSecret42" not in r.text


def test_secrets_not_logged(client, caplog):
    with caplog.at_level(logging.INFO):
        client.post("/api/auth/login", json={"email": "admin@agro.kz", "password": "LeakCheck987"})
        client.post("/api/auth/login", json={"email": "admin@agro.kz", "password": "admin123"})
    ours = " ".join(r.getMessage() for r in caplog.records if r.name.startswith("agrochoice"))
    assert "login" in ours and "LeakCheck987" not in ours and "admin123" not in ours and "admin@agro.kz" not in ours


def test_sql_injection_is_plain_text(client, plain):
    assert client.get("/api/fields", params={"search": "' OR 1=1 --"}, headers=plain).json() == []


def test_oversized_numbers(client, plain):
    client.post("/api/subscription", json={"plan": "pro"}, headers=plain)
    r = client.post("/api/montecarlo", json={"yield": 1e308, "price": 1e308, "cost": 1, "area": 1}, headers=plain)
    assert r.status_code == 400


def test_security_headers(client):
    h = client.get("/health").headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
