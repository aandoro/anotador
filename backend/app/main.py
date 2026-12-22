from typing import Dict
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings


def create_app() -> FastAPI:
    is_production = settings.ENVIRONMENT.strip().lower() == "production"
    application = FastAPI(
        title=settings.PROJECT_NAME,
        version=settings.VERSION,
        openapi_url=None if is_production else f"{settings.API_V1_STR}/openapi.json",
        docs_url=None if is_production else "/docs",
        redoc_url=None if is_production else "/redoc",
    )

    if settings.BACKEND_CORS_ORIGINS or settings.BACKEND_CORS_ORIGIN_REGEX:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=settings.BACKEND_CORS_ORIGINS,
            allow_origin_regex=(
                settings.BACKEND_CORS_ORIGIN_REGEX
                if settings.BACKEND_CORS_ORIGIN_REGEX
                else None
            ),
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    application.include_router(api_router, prefix=settings.API_V1_STR)

    @application.get("/", tags=["Root"], summary="Root service entrypoint")
    async def read_root() -> Dict[str, str]:
        payload: Dict[str, str] = {
            "message": f"Welcome to {settings.PROJECT_NAME}",
            "health": f"{settings.API_V1_STR}/health",
        }
        if not is_production:
            payload["docs"] = "/docs"
        return payload

    return application


app = create_app()
