from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.api.routes import router
from app.core.config import get_settings

from app.db.session import ensure_internship_columns

@asynccontextmanager
async def lifespan(_: FastAPI):
    # Add managed HTTP clients, database pools and model lifecycle here as those
    # components are introduced. Do not load a large embedding model at import time.

    # Ensure all replicated schema columns exist automatically
    ensure_internship_columns()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Private PMIS candidate-to-internship recommendation service.",
        root_path=settings.root_path,
        lifespan=lifespan,
    )
    application.include_router(router, prefix=settings.api_prefix)
    return application


app = create_app()
