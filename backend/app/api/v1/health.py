from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.database import db_manager
from app.core.redis import redis_manager
from app.shared.schemas import ApiResponse, ResponseMeta

router = APIRouter(prefix="/health", tags=["Health"])


class LivenessData(BaseModel):
    status: str


class ReadinessData(BaseModel):
    status: str
    dependencies: dict[str, dict[str, str]]


@router.get("/live", response_model=ApiResponse[LivenessData])
async def health_live(request: Request) -> ApiResponse[LivenessData]:
    return ApiResponse(
        data=LivenessData(status="ok"),
        meta=ResponseMeta(request_id=getattr(request.state, "request_id", None)),
    )


@router.get("/ready", response_model=ApiResponse[ReadinessData])
async def health_ready(request: Request) -> JSONResponse:
    db_status = await db_manager.check_health()
    redis_status = await redis_manager.check_health()

    db_ok = db_status.get("status") == "ok" and db_status.get("postgis") != "missing"
    redis_ok = redis_status.get("status") == "ok"
    overall_ok = db_ok and redis_ok

    payload: ApiResponse[ReadinessData] = ApiResponse(
        data=ReadinessData(
            status="ok" if overall_ok else "degraded",
            dependencies={
                "database": db_status,
                "redis": redis_status,
            },
        ),
        meta=ResponseMeta(request_id=getattr(request.state, "request_id", None)),
    )
    http_status = status.HTTP_200_OK if overall_ok else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=http_status, content=payload.model_dump())
