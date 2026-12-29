
from typing import Any

import yaml

from shared.paths import CONFIG_DIR


def load_yaml_config(filename: str) -> dict[str, Any]:
    config_path = CONFIG_DIR / filename

    if not config_path.is_file():
        raise FileNotFoundError(
            f"RoomOS configuration not found: {config_path}"
        )

    try:
        with config_path.open("r", encoding="utf-8") as file:
            config = yaml.safe_load(file)

    except yaml.YAMLError as exc:
        raise ValueError(
            f"Invalid YAML configuration: {config_path}"
        ) from exc

    if config is None:
        return {}

    if not isinstance(config, dict):
        raise ValueError(
            f"Expected a YAML mapping in {config_path}"
        )

    return config
