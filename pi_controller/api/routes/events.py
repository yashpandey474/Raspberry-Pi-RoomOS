
from fastapi import APIRouter, Query, Request

router = APIRouter(
    prefix="/events",
    tags=["events"],
)


@router.get("")
def get_events(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
    source: str | None = None,
    event_type: str | None = None,
):
    return {
        "events": request.app.state.event_service.get_events(
            limit=limit,
            source=source,
            event_type=event_type,
        )
    }
