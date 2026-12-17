from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mangum import Mangum

from app.api.datasets import dataset_router
from app.api.health import router
from app.core.config import Settings


def create_app(settings: Settings) -> FastAPI:
    api = FastAPI(title="EXITORA")
    api.add_middleware(
        CORSMiddleware, allow_origins=settings.allowed_origins, allow_methods=["GET", "POST"]
    )
    api.include_router(router)
    if settings.app_env != "production":
        api.include_router(dataset_router())
    return api


app = create_app(Settings())
handler = Mangum(app)
