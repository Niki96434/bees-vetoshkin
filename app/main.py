"""Точка входа FastAPI-приложения ФГИС «Сатурн»: превентивная защита пчёл."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.database import init_db
from app.routers import apiaries, places, plans, reports

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"
MVP_HTML_PATH = BASE_DIR / "mvp-bee.html"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Инициализирует таблицы БД при запуске приложения."""
    init_db()
    yield


app = FastAPI(
    title="ФГИС «Сатурн»: Превентивная защита пчёл (MVP)",
    description="Модуль расчёта буферных зон и адресного геооповещения пчеловодов при применении ПАТ.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(places.router, prefix="/api/v1")
app.include_router(apiaries.router, prefix="/api/v1")
app.include_router(plans.router, prefix="/api/v1")
app.include_router(reports.router, prefix="/api/v1")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", tags=["Health"])
def healthcheck() -> dict[str, str]:
    """Проверка работоспособности сервиса."""
    return {"status": "ok", "service": "saturn-bees-mvp"}


@app.get("/ui", include_in_schema=False)
def web_ui() -> FileResponse:
    """Веб-интерфейс для демонстрации сценариев MVP (mvp-bee.html)."""
    if MVP_HTML_PATH.is_file():
        return FileResponse(MVP_HTML_PATH)
    return FileResponse(STATIC_DIR / "index.html")
