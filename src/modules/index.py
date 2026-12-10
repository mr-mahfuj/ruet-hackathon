from fastapi import APIRouter

from .decide.decide_route import router as decide_router
from .health.health_route import router as health_router

router = APIRouter()
router.include_router(health_router)
router.include_router(decide_router)
