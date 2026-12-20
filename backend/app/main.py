import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mangum import Mangum

from app.api.datasets import dataset_router
from app.api.health import router
from app.core.config import Settings
from app.api.errors import install_errors
from app.repositories.registry import DatasetStore, Registry
from app.core.cloud import CloudFactory, cloud_store, resolver


def create_app(settings: Settings, store: DatasetStore | None = None, *,
               factory: CloudFactory = cloud_store) -> FastAPI:
    api = FastAPI(title="EXITORA")
    install_errors(api)
    api.add_middleware(
        CORSMiddleware, allow_origins=settings.allowed_origins, allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"]
    )
    api.include_router(router)
    if settings.storage_backend == "aws":
        api.include_router(dataset_router(None))
        if store is not None:
            raise ValueError("AWS mode requires seller-scoped storage")
        api.include_router(dataset_router(resolver(settings, factory), scheduled=settings.monitor_daily))
    elif settings.app_env != "production" and not os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        registry = store if store is not None else Registry()
        api.include_router(dataset_router(lambda _: registry))
    return api


app = create_app(Settings())
handler = Mangum(app)
