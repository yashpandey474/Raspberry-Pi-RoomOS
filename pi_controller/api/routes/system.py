
import asyncio

from datetime import datetime, timezone

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse


router = APIRouter(tags=["system"])


@router.get("/health/live")
async def liveness():
    return {"status": "alive"}


@router.get("/health/ready")
async def readiness(request: Request):
    app = request.app

    required_components = (
        "media_service",
        "command_router",
        "conversation_service",
        "voice_assistant",
        "tool_registry",
    )

    missing = [
        name
        for name in required_components
        if getattr(app.state, name, None) is None
    ]

    ready = (
        getattr(app.state, "startup_complete", False)
        and not missing
    )

    result = {
        "status": "ready" if ready else "not_ready",
        "missing_components": missing,
    }

    return JSONResponse(
        content=result,
        status_code=200 if ready else 503,
    )


@router.get("/system/status")
async def system_status(request: Request):
    app = request.app

    host = await asyncio.to_thread(
        app.state.system_health_service.get_status
    )

    presence_service = getattr(
        app.state, "presence_service", None
    )

    presence = (
        presence_service.get_state()
        if presence_service is not None
        else None
    )

    components = {
        "core": (
            "ready"
            if getattr(app.state, "startup_complete", False)
            else "not_ready"
        ),
        "voice": (
            "initialized"
            if getattr(app.state, "voice_assistant", None)
            else "unavailable"
        ),
        "ai_engine": {
            "client_initialized": (
                getattr(app.state, "ai_engine_client", None)
                is not None
            ),
            "connectivity": "not_probed",
        },
        "weather": (
            "initialized"
            if getattr(app.state, "weather_service", None)
            else "unavailable"
        ),
        "media": (
            "initialized"
            if getattr(app.state, "media_service", None)
            else "unavailable"
        ),
        "timer": (
            "initialized"
            if getattr(app.state, "timer_tool", None)
            else "unavailable"
        ),
        "camera": {
            "service_initialized": presence_service is not None,
            "camera_available": (
                presence.get("camera_available")
                if presence is not None
                else False
            ),
            "activity_state": (
                presence.get("activity_state")
                if presence is not None
                else "unknown"
            ),
        },
    }

    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "application": {
            "name": "RoomOS Core",
            "version": "0.1.0",
            "status": (
                "ready"
                if getattr(app.state, "startup_complete", False)
                else "not_ready"
            ),
        },
        "host": host,
        "components": components,
    }
