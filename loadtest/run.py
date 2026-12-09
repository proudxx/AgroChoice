"""Жүктеме сценарийлерін ретімен орындау және серверлік CPU/RAM өлшеу.

Қолданылуы: python loadtest/run.py <белгі> [users:seconds ...]
"""
import csv
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psutil
import requests

ROOT = Path(__file__).resolve().parent.parent
PREPARE = """
from sqlmodel import Session
from app.db import engine
from app.models import User
from app.security import hash_password
from app.seed import seed, seed_user_fields
seed()
with Session(engine) as db:
    h = hash_password("LoadTest2026")
    for i in range(100):
        u = User(name=f"Load {i}", email=f"load{i}@t.kz", password_hash=h, plan="enterprise")
        db.add(u); db.flush(); seed_user_fields(db, u.id)
    db.commit()
"""


def run(label: str, users: int, seconds: int) -> dict:
    out = ROOT / "loadtest" / "results" / label
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, AGRO_DB=tempfile.mktemp(suffix=".sqlite3"))
    subprocess.run([sys.executable, "-c", PREPARE], cwd=ROOT, env=env, check=True)
    log = open(out / f"server_{users}.log", "w")
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8014", "--no-access-log"],
                              cwd=ROOT, env=env, stdout=log, stderr=log)
    try:
        for _ in range(60):
            try:
                requests.get("http://127.0.0.1:8014/health", timeout=1)
                break
            except requests.RequestException:
                time.sleep(.5)
        proc = psutil.Process(server.pid)
        proc.cpu_percent()
        load = subprocess.Popen([sys.executable, "-m", "locust", "-f", "loadtest/locustfile.py", "--headless", "-u", str(users),
                                 "-r", str(max(1, users // 10)), "-t", f"{seconds}s", "--host", "http://127.0.0.1:8014",
                                 "--csv", str(out / f"u{users}"), "--only-summary"], cwd=ROOT, stdout=log, stderr=log)
        samples = []
        while load.poll() is None:
            time.sleep(2)
            samples.append((proc.cpu_percent(), proc.memory_info().rss / 1e6))
    finally:
        server.terminate()
        server.wait()
    rows = {r["Name"]: r for r in csv.DictReader(open(out / f"u{users}_stats.csv"))}
    total = rows["Aggregated"]
    n, fail = int(total["Request Count"]), int(total["Failure Count"])
    result = dict(users=users, seconds=seconds, requests=n, failures=fail, error_pct=round(fail / n * 100, 2),
                  rps=round(float(total["Requests/s"]), 1), avg_ms=round(float(total["Average Response Time"])),
                  median_ms=round(float(total["Median Response Time"])), p95_ms=round(float(total["95%"])), max_ms=round(float(total["Max Response Time"])),
                  cpu_avg=round(sum(c for c, _ in samples) / len(samples)), cpu_max=round(max(c for c, _ in samples)),
                  ram_max_mb=round(max(m for _, m in samples)),
                  endpoints={k: dict(n=int(v["Request Count"]), avg=round(float(v["Average Response Time"])), fail=int(v["Failure Count"])) for k, v in rows.items() if k != "Aggregated"})
    print(json.dumps({k: v for k, v in result.items() if k != "endpoints"}), flush=True)
    return result


if __name__ == "__main__":
    label = sys.argv[1] if len(sys.argv) > 1 else "run"
    plan = [tuple(map(int, a.split(":"))) for a in sys.argv[2:]] or [(5, 60), (20, 120), (50, 180), (100, 180)]
    results = [run(label, u, s) for u, s in plan]
    (ROOT / "loadtest" / "results" / label / "summary.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))
