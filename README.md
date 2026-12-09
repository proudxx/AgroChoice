# AgroChoice

Топырақты бағалау, өнімділік болжамы және дақыл таңдау жүйесі (FastAPI + SQLite + Random Forest + HTML/JS).

## Іске қосу (Windows)
    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python -m uvicorn app.main:app --port 8000

Интерфейс: http://127.0.0.1:8000  ·  Swagger: http://127.0.0.1:8000/docs
Демо: admin@agro.kz / admin123 (тек жергілікті демонстрацияға)

## Тест
    .venv\Scripts\python -m pytest

## Docker
    docker compose up --build

## Шектеулер
Өнімділік тарихы, датчиктер, техника және төлемдер — демонстрациялық. Пошта жіберу жоқ.

## Жүктемелік және қауіпсіздік тесті (№8)
    .venv\Scripts\python -m pip install -r requirements-dev.txt
    .venv\Scripts\python loadtest\run.py windows      (шамамен 10 минут)
    .venv\Scripts\bandit -r app -ll

## CI
.github/workflows/test.yml әр push пен pull request кезінде Bandit пен pytest-ті орындайды.
Құпиясөз: кемінде 8 таңба, әріп және сан.
