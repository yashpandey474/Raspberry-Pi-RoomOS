import asyncio


class SystemHealthTool:
    name = "get_system_health"

    description = (
        "Get CPU usage, memory usage, disk usage, "
        "temperature, power status and uptime "
        "of the device running RoomOS."
    )

    parameters = {
        "type": "object",
        "properties": {},
        "required": [],
        "additionalProperties": False,
    }

    def __init__(self, health_service):
        self.health_service = health_service

    async def execute(self, arguments: dict) -> dict:
        return await asyncio.to_thread(
            self.health_service.get_status
        )