import asyncio
import json
import logging

import httpx
from websockets.asyncio.client import connect
from urllib.parse import urlencode, urlsplit

logger = logging.getLogger(__name__)

def get_youtube_search_url(
        query: str,
        base_url: str = "https://www.youtube.com/results",
        query_param: str = "search_query",
    ) -> str:
    base_url = base_url.rstrip("/")
    query = query.strip()
    query_params = urlencode({query_param: query})
    return f"{base_url}?{query_params}"

class BrowserUnavailable(RuntimeError):
    pass

class BrowserController:

    def __init__(
        self,
        remote_debugging_url: str,
        dashboard_url: str,
        navigation_timeout_seconds: int = 5,
    ):
        parsed = urlsplit(remote_debugging_url)

        if parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError(
                "Browser debugging endpoint must use loopback."
            )

        self.debug_url = remote_debugging_url.rstrip("/")
        self.dashboard_url = dashboard_url
        self.navigation_timeout = navigation_timeout_seconds

        self.client = httpx.AsyncClient(timeout=3.0)
        self._navigation_lock = asyncio.Lock()

    async def _get_active_page(self) -> str:
        try:
            response = await self.client.get(
                f"{self.debug_url}/json/list"
            )
            response.raise_for_status()

            targets = response.json()

        except (httpx.HTTPError, ValueError) as exc:
            raise BrowserUnavailable(
                "Unable to connect to RoomOS browser."
            ) from exc

        pages = [
            target
            for target in targets
            if target.get("type") == "page"
            and target.get("webSocketDebuggerUrl")
        ]

        if not pages:
            raise BrowserUnavailable(
                "No controllable browser page found."
            )

        return pages[0]["webSocketDebuggerUrl"]

    async def _navigate(self, url: str) -> None:
        async with self._navigation_lock:
            websocket_url = await self._get_active_page()

            try:
                async with connect(
                    websocket_url,
                    open_timeout=3,
                    close_timeout=2,
                ) as websocket:

                    await websocket.send(json.dumps({
                        "id": 1,
                        "method": "Page.navigate",
                        "params": {"url": url},
                    }))

                    while True:
                        response = json.loads(
                            await asyncio.wait_for(
                                websocket.recv(),
                                timeout=self.navigation_timeout,
                            )
                        )

                        # CDP can send unsolicited events.
                        if response.get("id") != 1:
                            continue

                        if "error" in response:
                            raise BrowserUnavailable(
                                str(response["error"])
                            )

                        result = response.get("result", {})

                        if result.get("errorText"):
                            raise BrowserUnavailable(
                                result["errorText"]
                            )

                        return

            except BrowserUnavailable:
                raise

            except Exception as exc:
                logger.exception("Browser navigation failed.")
                raise BrowserUnavailable(
                    "Unable to navigate browser."
                ) from exc

    async def open_youtube_search(self, query: str) -> None:
        query = query.strip()

        if not query or len(query) > 200:
            raise ValueError("Invalid YouTube search query.")

        url = get_youtube_search_url(query)

        await self._navigate(url)

        logger.info("Opened YouTube search for url: %s", url)

    async def return_to_dashboard(self) -> None:
        await self._navigate(self.dashboard_url)
        logger.info("Returned browser to RoomOS dashboard.")

    async def close(self) -> None:
        await self.client.aclose()