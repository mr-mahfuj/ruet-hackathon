from fastapi import APIRouter, status

from .health_serializer import serialize_health

router = APIRouter()


@router.get("/health", status_code=status.HTTP_200_OK)
async def health() -> dict[str, str]:
    return serialize_health()
