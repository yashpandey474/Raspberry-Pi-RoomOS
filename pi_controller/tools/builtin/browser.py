
import asyncio
import logging

from pi_controller.services.browser_controller import (
    BrowserController,
    BrowserUnavailable,
)

logger = logging.getLogger(__name__)


class YouTubeSearchTool:

    name = "search_youtube"

    description = (
        "Search YouTube for videos matching a user's query "
        "and open the YouTube search results on the RoomOS monitor. "
        "This does not select or start a video. The user must "
        "manually select a result."
    )

    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The topic or keywords to search for.",
            }
        },
        "required": ["query"],
        "additionalProperties": False,
    }

    def __init__(self, browser_controller, event_service):
        self.browser_controller = browser_controller
        self.event_service = event_service

    async def execute(self, arguments: dict) -> dict:
        query = arguments.get("query")

        if not isinstance(query, str) or not query.strip():
            return {
                "status": "error",
                "message": "A valid YouTube search query is required.",
            }

        try:
            await self.browser_controller.open_youtube_search(query)

            await asyncio.to_thread(
                self.event_service.publish,
                event_type="youtube_search_opened",
                source="browser",
                data={},
            )

            return {
                "status": "success",
                "message": (
                    "YouTube search results are now open on the "
                    "RoomOS monitor. The user must select a video."
                ),
            }

        except BrowserUnavailable as exc:
            logger.warning("Unable to open YouTube search: %s", exc)

            return {
                "status": "error",
                "message": (
                    "The RoomOS browser is unavailable. "
                    "Please try again later."
                ),
            }


class ReturnToRoomOSDashboardTool:

    name = "return_to_roomos_dashboard"

    description = (
        "Return the RoomOS monitor browser to the RoomOS dashboard "
        "from YouTube or another page opened by RoomOS."
    )

    parameters = {
        "type": "object",
        "properties": {},
        "required": [],
        "additionalProperties": False,
    }

    def __init__(self, browser_controller, event_service):
        self.browser_controller = browser_controller
        self.event_service = event_service

    async def execute(self, arguments: dict) -> dict:
        try:
            await self.browser_controller.return_to_dashboard()

            await asyncio.to_thread(
                self.event_service.publish,
                event_type="roomos_dashboard_restored",
                source="browser",
                data={},
            )

            return {
                "status": "success",
                "message": "The RoomOS dashboard is now displayed.",
            }

        except BrowserUnavailable as exc:
            logger.warning("Unable to restore RoomOS dashboard: %s", exc)

            return {
                "status": "error",
                "message": (
                    "Unable to control the RoomOS browser currently."
                ),
            }
