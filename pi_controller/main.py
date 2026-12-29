import asyncio

from fastapi import FastAPI
from contextlib import asynccontextmanager
from pi_controller.core.command_router import CommandRouter
from pi_controller.core.conversation_service import ConversationService
from pi_controller.core.conversation_store import ConversationStore
from pi_controller.media.adaptors.fake import FakeMediaPlayer
from pi_controller.media.contracts import Track
from pi_controller.media.service import MediaService
from pi_controller.services.location_service import LocationService
from pi_controller.voice.assistant import VoiceAssistant
from pi_controller.voice.audio_capture import SoundDeviceAudioCapture
from pi_controller.voice.audio_output import SoundDeviceAudioOutput
from pi_controller.voice.stt import VoskSTT
from pi_controller.voice.tts import PiperTTS
from pi_controller.api.routes.media import router as media_router
from pi_controller.api.routes.assistant import router as assistant_router
from pi_controller.api.routes.voice import router as voice_router
from pi_controller.tools.registry import ToolRegistry
from pi_controller.tools.builtin import register_builtin_tools
from pi_controller.api.routes.weather import router as weather_router
from pi_controller.services.presence_service import PresenceService
from pi_controller.api.routes.presence import router as presence_router
from pi_controller.api.routes.system import router as system_router
from pi_controller.services.system_health_service import SystemHealthService
from pi_controller.services.event_service import RoomEventService
from pi_controller.api.routes.events import router as events_router
from pi_controller.clients.ai_engine import AIEngineClient
from pi_controller.services.weather_service import (
    OpenMeteoWeatherService,
)
from pi_controller.tools.builtin.weather import WeatherTool
from pi_controller.services.browser_controller import BrowserController
from pi_controller.tools.builtin.browser import (
    YouTubeSearchTool,
    ReturnToRoomOSDashboardTool,
)
from pi_controller.api.routes.health import router as health_router

from shared.paths import (
    PROJECT_ROOT,
    DATA_DIR,
    resolve_project_path,
)
from shared.config_loader import load_yaml_config

from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse

import os
import logging

from shared.logging_config import configure_logging
import yaml
from pathlib import Path


configure_logging()

logger = logging.getLogger(__name__)

DATA_DIR.mkdir(parents=True, exist_ok=True)

def initialise_weather_service(location: dict) -> OpenMeteoWeatherService:
    weather_config = load_yaml_config("weather.yaml")

    config_location = weather_config["location"]
    cache = weather_config["cache"]
    limits = weather_config["limits"]
    storage = weather_config["storage"]

    if location["latitude"] is None or location["longitude"] is None:
        raise RuntimeError("Configure the RoomOS weather coordinates.")

    weather_service = OpenMeteoWeatherService(
        latitude=location["latitude"],
        longitude=location["longitude"],
        timezone_name=config_location["timezone"],
        database_path=storage["database_path"],
        cache_ttl_seconds=cache["ttl_seconds"],
        stale_if_error_seconds=cache["stale_if_error_seconds"],
        max_requests_per_day=limits["max_requests_per_day"],
        location_metadata=location,
    )
    return weather_service

def initialise_browser_controller() -> BrowserController:
    project_root = Path(__file__).resolve().parents[1]

    browser_config = load_yaml_config("browser.yaml")["browser"]
    browser_controller = BrowserController(
        remote_debugging_url=browser_config[
            "remote_debugging_url"
        ],
        dashboard_url=browser_config["dashboard_url"],
        navigation_timeout_seconds=browser_config[
            "navigation_timeout_seconds"
        ],
    )

    return browser_controller

def register_browser_tools(
    tool_registry: ToolRegistry = None,
    browser_controller: BrowserController = None,
    app: FastAPI = None
):
    tool_registry.register(
        YouTubeSearchTool(
            browser_controller,
            app.state.event_service,
        )
    )

    tool_registry.register(
        ReturnToRoomOSDashboardTool(
            browser_controller,
            app.state.event_service,
        )
    )
    
def initialise_presence_service(
    event_service: RoomEventService
) -> PresenceService:
    camera_config = load_yaml_config("camera.yaml")["camera"]

    detection = camera_config["detection"]

    presence_service = PresenceService(
        event_service=event_service,
        camera_index=camera_config["device_index"],
        width=camera_config["width"],
        height=camera_config["height"],
        fps=camera_config["fps"],
        processing_width=camera_config["processing_width"],
        min_contour_area=detection["min_contour_area"],
        confirm_frames=detection["confirm_frames"],
        warmup_frames=detection["warmup_frames"],
        presence_timeout_seconds=detection[
            "presence_timeout_seconds"
        ],
    )
    return presence_service

def initialise_media_player() -> FakeMediaPlayer:
    return FakeMediaPlayer(tracks=[
        Track(id="1", title="Track One", artist="Artist One"),
        Track(id="2", title="Track Two", artist="Artist Two"),
        Track(id="3", title="Track Three", artist="Artist Three"),
    ])


async def shutdown_roomos(app: FastAPI) -> None:

    async def safe_async_close(name, close):
        if close is None:
            return

        try:
            await close()
        except Exception:
            logger.exception("Failed to close %s", name)

    def safe_sync_close(name, close):
        if close is None:
            return

        try:
            close()
        except Exception:
            logger.exception("Failed to close %s", name)

    # Stop background camera processing first.
    presence = getattr(app.state, "presence_service", None)

    if presence is not None:
        try:
            await asyncio.to_thread(presence.stop)
        except Exception:
            logger.exception("Failed to stop presence service")

    # Close timer processes.
    timer = getattr(app.state, "timer_tool", None)

    if timer is not None:
        await safe_async_close("timer tool", timer.close)

    # Close browser integration.
    browser = getattr(app.state, "browser_controller", None)

    if browser is not None:
        await safe_async_close("browser controller", browser.close)

    # Close weather HTTP client.
    weather = getattr(app.state, "weather_service", None)

    if weather is not None:
        await safe_async_close("weather service", weather.close)

    # Close AI Engine HTTP client.
    ai_client = getattr(app.state, "ai_engine_client", None)

    if ai_client is not None:
        await safe_async_close("AI Engine client", ai_client.close)

    # Finally, close event persistence.
    event_service = getattr(app.state, "event_service", None)

    if event_service is not None:
        safe_sync_close(
            "RoomOS stopping event",
            lambda: event_service.publish(
                event_type="roomos_stopping",
                source="core",
            ),
        )

        safe_sync_close("event service", event_service.close)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.startup_complete = False

    app.state.event_service = None
    app.state.ai_engine_client = None
    app.state.weather_service = None
    app.state.presence_service = None
    app.state.browser_controller = None
    app.state.timer_tool = None

    try:
        app.state.event_service = RoomEventService(
            database_path=str(
                resolve_project_path("data/room_events.sqlite3")
            )
        )
        tool_registry = ToolRegistry()
        app.state.tool_registry = tool_registry

        try:

            app.state.browser_controller = initialise_browser_controller()
            logger.info("Browser controller initialized.")
            register_browser_tools(
                tool_registry=app.state.tool_registry,
                browser_controller=app.state.browser_controller,
                app=app
            )
            logger.info("Browser tools registered.")
        except Exception:
            logger.exception(
                "Browser integration unavailable. "
                "Continuing without browser tools."
            )

        player = initialise_media_player()

        app.state.media_service = MediaService(player)
        app.state.ai_engine_client = AIEngineClient(
            base_url=os.getenv(
                "ROOMOS_AI_ENGINE_URL",
                "http://127.0.0.1:8001"
            )
        )
        app.state.conversation_store = ConversationStore()
        app.state.command_router = CommandRouter(
            media_service=app.state.media_service
        )
        app.state.location_service = LocationService()

        try:
            # geocoder.ip() is synchronous, so don't block the event loop.
            current_location = await asyncio.to_thread(
                app.state.location_service.get_location
            )

            app.state.weather_service = initialise_weather_service(
                current_location
            )

            tool_registry.register(
                WeatherTool(app.state.weather_service)
            )

        except Exception:
            logger.exception(
                "Weather initialization failed. RoomOS will run without weather."
            )


        try:
            presence_service = initialise_presence_service(
                event_service=app.state.event_service
            )
            app.state.presence_service = presence_service
            presence_service.start()

        except Exception:
            logger.exception("Unable to initialize presence service.")

        app.state.system_health_service = SystemHealthService()
        timer_tool = register_builtin_tools(
            tool_registry,
            app.state.system_health_service
        )
        app.state.timer_tool = timer_tool
        app.state.conversation_service = ConversationService(
            conversation_store=app.state.conversation_store,
            ai_engine_client=app.state.ai_engine_client,
            command_router=app.state.command_router,
            tool_registry=app.state.tool_registry
        )
        app.state.voice_assistant = VoiceAssistant(
            conversation_service=app.state.conversation_service,
            audio_capture=SoundDeviceAudioCapture(
                input_device_name="MacBook Air Microphone"
            ),
            stt=VoskSTT(
                model_path=str(
                    resolve_project_path(
                        "models/stt/vosk-model-small-en-us-0.15"
                    )
                )
            ),
            audio_output=SoundDeviceAudioOutput(),
            tts=PiperTTS(
                model_path=str(
                    resolve_project_path(
                        "models/tts/en_US-lessac-medium"
                    )
                )
            )
        )
        app.state.event_service.publish(
            event_type="roomos_started",
            source="core",
            data={"version": "0.1.0"},
        )

        app.state.startup_complete = True
        logger.info("RoomOS Core startup complete.")
        yield
    finally:
        app.state.startup_complete = False
        logger.info("Shutting down RoomOS Core services...")
        await shutdown_roomos(app)
        logger.info("RoomOS Core shutdown complete.")

app = FastAPI(
    title="RoomOS Core",
    version="0.1.0",
    description="Local-first room operating system",
    lifespan=lifespan
)

routers = [
    media_router, 
    assistant_router, 
    voice_router, 
    weather_router, 
    presence_router,
    system_router,
    events_router,
    health_router
]
for router in routers:
    app.include_router(router)

# Add in the dashboard serving endpoint
DASHBOARD_DIR = PROJECT_ROOT / "dashboard"

app.mount(
    "/dashboard",
    StaticFiles(directory=str(DASHBOARD_DIR), html=True),
    name="dashboard",
)


@app.get("/", include_in_schema=False)
async def dashboard_home():
    return RedirectResponse(url="/dashboard/")