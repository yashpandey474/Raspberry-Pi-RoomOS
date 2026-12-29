
from pathlib import Path


# shared/paths.py is one directory below the project root.
PROJECT_ROOT = Path(__file__).resolve().parents[1]

CONFIG_DIR = PROJECT_ROOT / "config"
DATA_DIR = PROJECT_ROOT / "data"
MODELS_DIR = PROJECT_ROOT / "models"


def resolve_project_path(path: str | Path) -> Path:
    """
    Resolve relative paths against the RoomOS project root.
    Absolute paths are preserved.
    """
    candidate = Path(path).expanduser()

    if candidate.is_absolute():
        return candidate

    return (PROJECT_ROOT / candidate).resolve()
