from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mangum import Mangum

from app.api.datasets import dataset_router
from app.api.health import router
from app.core.config import Settings
from app.api.errors import install_errors
from app.repositories.registry import DatasetStore


def create_app(settings: Settings, store: DatasetStore | None = None) -> FastAPI:
    api = FastAPI(title="EXITORA")
    install_errors(api)
    api.add_middleware(
        CORSMiddleware, allow_origins=settings.allowed_origins, allow_methods=["GET", "POST"]
    )
    api.include_router(router)
    if settings.app_env != "production":
        api.include_router(dataset_router(store))
    return api


app = create_app(Settings())
handler = Mangum(app)
