"""AgroChoice сервері: REST API және веб-интерфейс."""
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from .routers import admin, analytics, auth, billing, farm
from .seed import seed

WEB = Path(__file__).resolve().parent.parent / "web" / "index.html"


@asynccontextmanager
async def lifespan(_):
    seed()
    yield


app = FastAPI(title="AgroChoice API", version="2.0", description="Топырақты бағалау, өнімділік болжамы және дақыл таңдау", lifespan=lifespan)
for r in (auth.router, farm.router, analytics.router, billing.router, admin.router):
    app.include_router(r)

log = logging.getLogger("agrochoice")


@app.exception_handler(RequestValidationError)
async def bad_request(_: Request, exc: RequestValidationError):
    """400; енгізілген мәндер (құпиясөз де) жауапқа қайтарылмайды."""
    errors = exc.errors()
    if any(e["type"] == "json_invalid" for e in errors):
        return JSONResponse({"detail": "JSON форматы қате"}, 400)
    parts = [f"{e['loc'][-1]}: {e['msg'].removeprefix('Value error, ')}" for e in errors]
    return JSONResponse({"detail": "Енгізілген деректерді тексеріңіз — " + "; ".join(parts)}, 400)


@app.exception_handler(OverflowError)
async def too_big(_: Request, __: OverflowError):
    return JSONResponse({"detail": "Сан тым үлкен"}, 400)


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception):
    log.error("unhandled %s at %s", type(exc).__name__, request.url.path)
    return JSONResponse({"detail": "Серверде ішкі қате"}, 500)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.get("/health", tags=["Қызмет"])
def health():
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(WEB)
