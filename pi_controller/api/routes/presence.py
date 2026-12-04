from fastapi import APIRouter, Request
from datetime import datetime, timezone

from fastapi import HTTPException
from fastapi.responses import Response

from pi_controller.services.presence_service import CameraUnavailable
import logging

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/presence",
    tags=["presence"],
)


@router.get("/state")
def get_presence_state(request: Request):
    service = request.app.state.presence_service

    if service is None:
        return {
            "camera_available": False,
            "activity_state": "unknown",
            "motion_detected": False,
            "last_motion_at": None,
            "last_error": "Presence service unavailable.",
            "events": [],
        }

    return service.get_state()

# Endpoint to get the latest snapshot jpg from the camera

@router.get("/snapshot")
def get_presence_snapshot(request: Request):
    service = request.app.state.presence_service

    if service is None:
        raise HTTPException(
            status_code=503,
            detail="Presence service is unavailable.",
        )

    try:
        image_bytes, captured_at = service.get_snapshot_jpeg()
        logger.info(f"Snapshot captured at {datetime.fromtimestamp(captured_at, tz=timezone.utc).isoformat()}")
    except CameraUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    return Response(
        content=image_bytes,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Captured-At": datetime.fromtimestamp(
                captured_at,
                tz=timezone.utc,
            ).isoformat(),
        },
    )
