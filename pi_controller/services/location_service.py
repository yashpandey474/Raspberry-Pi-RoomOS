
import geocoder
import json
import logging

from pathlib import Path

logger = logging.getLogger(__name__)


class LocationService:

    def __init__(self, storage_path: str = "data/location.json"):
        self.storage_path = Path(storage_path)

    def get_location(self) -> dict:
        """Load saved location, detecting it only when necessary."""
        if self.storage_path.exists():
            try:
                location = json.loads(self.storage_path.read_text())
                self._validate(location)
                logger.info(
                    "Loaded saved location: %s, %s",
                    location.get("city"),
                    location.get("country"),
                )
                return location
            except (ValueError, OSError, json.JSONDecodeError):
                logger.warning("Saved location is invalid; detecting again.")

        location = self.detect_location()
        self.save_location(location)
        return location

    def detect_location(self) -> dict:
        result = geocoder.ip("me")

        if not result.ok or not result.latlng:
            raise RuntimeError("IP geolocation returned no coordinates")

        latitude, longitude = result.latlng

        location = {
            "latitude": latitude,
            "longitude": longitude,
            "city": result.city,
            "state": result.state,
            "country": result.country,
            "timezone": "auto",
        }

        self._validate(location)

        logger.info(
            "Detected approximate location: %s, %s",
            result.city,
            result.country,
        )
        return location

    def save_location(self, location: dict) -> None:
        self._validate(location)
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)

        # Write atomically so an interrupted write doesn't corrupt the file.
        temporary_path = self.storage_path.with_suffix(".tmp")
        temporary_path.write_text(json.dumps(location, indent=2))
        temporary_path.replace(self.storage_path)

    @staticmethod
    def _validate(location: dict) -> None:
        latitude = location.get("latitude")
        longitude = location.get("longitude")

        if latitude is None or longitude is None:
            raise ValueError("Location coordinates are missing.")

        if not -90 <= float(latitude) <= 90:
            raise ValueError("Invalid latitude.")

        if not -180 <= float(longitude) <= 180:
            raise ValueError("Invalid longitude.")
