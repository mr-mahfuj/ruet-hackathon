from fastapi import APIRouter

from .health.health_route import router as health_router

router = APIRouter()
router.include_router(health_router)
