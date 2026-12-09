"""Интеграциялық тесттер: нақты Uvicorn процесі + requests (HTTP → API → SQLite).

Әр сұраныстың статус-коды мен жауабы evidence/api_results.json файлына жазылады.
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import pytest
import requests

ROOT = Path(__file__).resolve().parent.parent
LOG: list[dict] = []


@pytest.fixture(scope="module")
def base():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, AGRO_DB=os.path.join(tempfile.mkdtemp(), "int.sqlite3"))
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)], cwd=ROOT, env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            requests.get(url + "/health", timeout=1)
            break
        except requests.RequestException:
            time.sleep(.2)
    yield url
    server.terminate()
    server.wait()
    (ROOT / "evidence").mkdir(exist_ok=True)
    (ROOT / "evidence" / "api_results.json").write_text(json.dumps(LOG, ensure_ascii=False, indent=1), encoding="utf-8")


@pytest.fixture(scope="module")
def auth(base):
    r = requests.post(base + "/api/auth/login", json={"email": "admin@agro.kz", "password": "admin123"}, timeout=20)
    return {"Authorization": "Bearer " + r.json()["token"]}


def send(case, method, url, expected, **kw):
    r = requests.request(method, url, timeout=30, **kw)
    LOG.append(dict(case=case, method=method, path=url.split("/", 3)[-1], expected=expected, status=r.status_code, body=r.text[:160]))
    assert r.status_code == expected, r.text
    return r


FULL = dict(name="HTTP алқабы", area=50, soil_type="Қара қоңыр", ph_level=7, fertility="орташа", water_avail="төмен",
            crop_id=3, current_moisture=30, current_temp=24)


def test_get(base, auth):
    assert len(send("GET деректерді алу", "GET", base + "/api/fields", 200, headers=auth).json()) == 4


def test_post_put_delete_cycle(base, auth):
    fid = send("POST жаңа дерек", "POST", base + "/api/fields", 201, headers=auth, json=FULL).json()["id"]
    url = f"{base}/api/fields/{fid}"
    send("PUT өзгерту", "PUT", url, 200, headers=auth, json={**FULL, "area": 75})
    assert send("GET өзгерісті тексеру", "GET", url, 200, headers=auth).json()["area"] == 75
    send("DELETE жою", "DELETE", url, 204, headers=auth)
    send("Жойылған ресурс", "GET", url, 404, headers=auth)


def test_empty_body(base, auth):
    send("Бос дерек", "POST", base + "/api/fields", 400, headers=auth, json={})


def test_malformed_json(base, auth):
    send("Қате JSON", "POST", base + "/api/fields", 400, headers={**auth, "Content-Type": "application/json"}, data="{name:")


def test_unknown_id(base, auth):
    send("Жоқ идентификатор", "PUT", base + "/api/fields/999999", 404, headers=auth, json=FULL)


def test_huge_id(base, auth):
    send("Тым үлкен идентификатор", "GET", base + "/api/fields/" + "9" * 30, 400, headers=auth)


def test_without_token(base):
    send("Авторизациясыз", "GET", base + "/api/fields", 401)


def test_ui_is_served(base):
    assert "AgroChoice" in send("Интерфейс", "GET", base + "/", 200).text


def test_forecast_is_written_to_history(base, auth):
    fid = requests.get(base + "/api/fields", headers=auth, timeout=30).json()[0]["id"]
    send("Болжам", "POST", base + "/api/forecast", 200, headers=auth, json={"field_id": fid, "crop_id": 1})
    history = send("Болжам тарихта", "GET", base + "/api/dashboard", 200, headers=auth).json()["history"]
    assert history[0]["method"] == "Болжам"
