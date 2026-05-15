from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import Settings, get_settings
from app.logging_config import setup_logging
from app.middleware import RequestIdMiddleware
from app.routers import generate, comic, history, traces, themes


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    Path(settings.comic_storage_dir).mkdir(parents=True, exist_ok=True)
    Path(settings.history_file).parent.mkdir(parents=True, exist_ok=True)
    if settings.trace_enabled:
        Path(settings.trace_dir).mkdir(parents=True, exist_ok=True)
        from app.graphs.trace_store import TraceStore
        TraceStore(settings.trace_dir, settings.trace_retention_days).cleanup()
    yield


def create_app() -> FastAPI:
    settings = get_settings()

    setup_logging(log_file="logs/backend.log", level=settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    data_dir = Path("data")
    if data_dir.exists():
        app.mount("/data", StaticFiles(directory="data"), name="data")
    # 主题概念艺术素材静态挂载
    assets_dir = Path("assets/themes")
    if assets_dir.exists():
        app.mount("/assets/themes", StaticFiles(directory="assets/themes"), name="theme_assets")
    app.include_router(generate.router)
    app.include_router(comic.router)
    app.include_router(history.router)
    app.include_router(traces.router)
    app.include_router(themes.router)

    @app.get("/health")
    async def health_check():
        return {"status": "ok", "app": "You in Parallel Universes"}

    @app.get("/api/config")
    async def get_config(settings: Settings = Depends(get_settings)):
        """返回前端所需的超时配置（秒），前端据此设置 fetch timeout。"""
        return {
            "script_timeout_s": settings.vision_llm_timeout,
            "comic_timeout_s": settings.qwen_image_timeout,
        }

    return app


app = create_app()
