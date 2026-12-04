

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
    """
    Confirms that essential RoomOS components were initialised.

    Optional dependencies such as the Mac AI Engine
    should not make the entire system unavailable.
    """

    required_components = [
        "conversation_store",
        "conversation_service",
    ]

    missing = [
        component
        for component in required_components
        if getattr(request.app.state, component, None) is None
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
        version="0.1.0"
    )