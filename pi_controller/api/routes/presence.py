from fastapi import APIRouter, Request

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