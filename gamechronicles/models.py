from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass
class Screenshot:
    app_id: int
    path: Path
    taken_at: datetime
    file_size: int = 0
    filename: str = field(init=False)
    path_key: str = field(init=False)

    def __post_init__(self) -> None:
        self.filename = self.path.name
        self.path_key = str(self.path)


@dataclass
class GameInfo:
    app_id: int
    name: str
    header_image: str = ""
    capsule_image: str = ""
    library_hero: str = ""
    short_description: str = ""
    developers: list[str] = field(default_factory=list)
    publishers: list[str] = field(default_factory=list)
    release_date: str = ""
    genres: list[str] = field(default_factory=list)
    screenshot_count: int = 0
    latest_shot_at: datetime | None = None
    local_header_path: Path | None = None
    local_hero_path: Path | None = None
    is_fallback: bool = False

    @property
    def poster_url(self) -> str:
        if self.header_image or self.capsule_image or self.library_hero:
            return self.header_image or self.capsule_image or self.library_hero
        return f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{self.app_id}/header.jpg"

    @property
    def hero_url(self) -> str:
        return (
            self.library_hero
            or f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{self.app_id}/library_hero.jpg"
        )

    @property
    def display_name(self) -> str:
        return self.name or f"App {self.app_id}"


@dataclass
class TimelineGroup:
    label: str
    year: int
    month: int
    screenshots: list[Screenshot] = field(default_factory=list)
