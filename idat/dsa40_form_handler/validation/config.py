import json
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel

from idat.dsa40_form_handler.schema import Condition, PlatformMapping  # noqa: TC001

if TYPE_CHECKING:
    from collections.abc import Iterable

_VLOPSE_CONFIG_DIR = Path(__file__).parent.parent / "fixtures" / "vlopses"

# Configs in the fixture directory that only exist for tests: skipped when loading
# all configs, but can still be loaded by name (load_mappings mastodon).
TEST_VLOPSES = ["mastodon", "myspace"]


class VLOPSEConfiguration(BaseModel):
    mappings: dict[str, PlatformMapping]
    conditions: dict[str, list[Condition]]


class FileConfigSource:
    """The VLOPSE mapping configs as JSON files, one per VLOPSE: tiktok.json.
    Currently without caching as it's only run on startup or during testing"""

    def __init__(self, config_directory: Path | None = None) -> None:
        self.directory = config_directory or _VLOPSE_CONFIG_DIR

    def load(self, platform_name: str) -> dict[str, object]:
        path = self.directory / _config_filename(platform_name)
        with path.open() as f:
            return json.load(f)

    def ls(self) -> list[str]:
        return [p.stem for p in self._files() if p.stem not in TEST_VLOPSES]

    def _files(self) -> Iterable[Path]:
        return sorted(self.directory.glob("*.json"))


def _config_filename(platform_name: str) -> str:
    """The config file of a VLOPSE: its name in lowercase ("TikTok" -> tiktok.json),
    as the files are named, so the lookup also works on case-sensitive filesystems."""
    return f"{platform_name.lower()}.json"
