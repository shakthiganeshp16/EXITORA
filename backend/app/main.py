from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mangum import Mangum

from app.api.health import router
from app.core.config import Settings


def create_app(settings: Settings) -> FastAPI:
    api = FastAPI(title="EXITORA")
    api.add_middleware(
        CORSMiddleware, allow_origins=settings.allowed_origins, allow_methods=["GET"]
    )
    api.include_router(router)
    return api


app = create_app(Settings())
handler = Mangum(app)
