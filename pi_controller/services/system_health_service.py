
import logging
import platform
import psutil
import shutil
import subprocess
import time

from pathlib import Path

logger = logging.getLogger(__name__)


class SystemHealthService:

    def __init__(self, disk_path: str = "/"):
        self.disk_path = disk_path

    def get_status(self) -> dict:
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage(self.disk_path)

        return {
            "hostname": platform.node(),
            "platform": platform.platform(),
            "architecture": platform.machine(),
            "cpu_cores": psutil.cpu_count(),
            "cpu_usage_percent": psutil.cpu_percent(interval=0.1),
            "cpu_temperature_c": self._cpu_temperature(),
            "memory": {
                "total_mb": round(memory.total / (1024 ** 2)),
                "available_mb": round(memory.available / (1024 ** 2)),
                "usage_percent": memory.percent,
            },
            "disk": {
                "path": self.disk_path,
                "total_gb": round(disk.total / (1024 ** 3), 2),
                "free_gb": round(disk.free / (1024 ** 3), 2),
                "usage_percent": disk.percent,
            },
            "uptime_seconds": round(
                time.time() - psutil.boot_time()
            ),
            "power": self._power_status(),
        }

    @staticmethod
    def _cpu_temperature():
        path = Path("/sys/class/thermal/thermal_zone0/temp")
        try:
            return round(int(path.read_text().strip()) / 1000, 1)
        except Exception:
            logger.debug("CPU temperature sensors unavailable.", exc_info=True)
            return None
    @staticmethod
    def _power_status():
        executable = shutil.which("vcgencmd")

        if executable is None:
            return {
                "available": False,
                "status": "not_supported",
            }

        try:
            result = subprocess.run(
                [executable, "get_throttled"],
                capture_output=True,
                text=True,
                timeout=2,
                check=True,
            )

            raw = result.stdout.strip().split("=")[-1]
            flags = int(raw, 16)

            current = {
                "undervoltage": bool(flags & (1 << 0)),
                "frequency_capped": bool(flags & (1 << 1)),
                "throttled": bool(flags & (1 << 2)),
                "soft_temperature_limit": bool(flags & (1 << 3)),
            }

            historical = {
                "undervoltage_occurred": bool(flags & (1 << 16)),
                "frequency_capped_occurred": bool(flags & (1 << 17)),
                "throttling_occurred": bool(flags & (1 << 18)),
                "soft_temperature_limit_occurred": bool(flags & (1 << 19)),
            }

            status = (
                "warning" if any(current.values())
                else "historical_warning" if any(historical.values())
                else "ok"
            )

            return {
                "available": True,
                "status": status,
                "raw_value": raw,
                "current": current,
                "historical": historical,
            }

        except (OSError, subprocess.SubprocessError, ValueError, IndexError):
            logger.exception("Unable to read Raspberry Pi power status.")
            return {
                "available": False,
                "status": "error",
            }
