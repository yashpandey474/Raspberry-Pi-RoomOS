

from fastapi import APIRouter, HTTPException, Request

from shared.contracts import HealthResponse

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
async def liveness():
    """
    Confirms that the RoomOS process is running.
    Does not depend on external services.
    """
    return HealthResponse(
        status="alive",
        service="roomos-core",
        version="0.1.0"
    )



@router.get("/ready")
async def readiness(request: Request):
    if not getattr(request.app.state, "startup_complete", False):
        raise HTTPException(
            status_code=503,
            detail="RoomOS startup is incomplete",
        )

    required_components = (
        "conversation_store",
        "conversation_service",
        "ai_engine_client",
    )

    missing = [
        name
        for name in required_components
        if getattr(request.app.state, name, None) is None
    ]

    if missing:
        raise HTTPException(
            status_code=503,
            detail={
                "status": "not_ready",
                "missing_components": missing,
            },
        )

    return HealthResponse(
        status="ready",
        service="roomos-core",
        version="0.1.0",
    )
