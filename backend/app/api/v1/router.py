from fastapi import APIRouter
from app.api.v1.endpoints import health, auth, users, exercises, records, trainers, sponsors

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["Health"])
api_router.include_router(auth.router, prefix="/auth", tags=["Auth"])
api_router.include_router(users.router, prefix="/users", tags=["Users"])
api_router.include_router(exercises.router, prefix="/exercises", tags=["Exercises"])
api_router.include_router(records.router, prefix="/records", tags=["Records"])
api_router.include_router(trainers.router, prefix="/trainers", tags=["Trainer relationships"])
api_router.include_router(sponsors.router, prefix="/sponsors", tags=["Sponsors"])