
from pathlib import Path

from shared.paths import (
    PROJECT_ROOT,
    resolve_project_path,
)


def test_relative_path_resolves_from_project_root():
    result = resolve_project_path("data/test.sqlite3")

    expected = (PROJECT_ROOT / "data/test.sqlite3").resolve()

    assert result == expected


def test_absolute_path_is_preserved():
    absolute_path = Path("/tmp/roomos-test.sqlite3")

    assert resolve_project_path(absolute_path) == absolute_path
