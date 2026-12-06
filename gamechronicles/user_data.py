from __future__ import annotations

import json
from pathlib import Path

USER_DATA_DIR = Path.home() / ".gamechronicles"
USER_DATA_FILE = USER_DATA_DIR / "user_data.json"


class UserDataStore:
    """Lightweight personal preferences and favorites persistence."""

    def __init__(self) -> None:
        USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.favorites: set[str] = set()
        self.steam_path: str | None = None
        self.language: str = "schinese"
        self.sidebar_sort: str = "count"  # "count" | "name" | "recent"
        self.tile_size: int = 260
        self._load()

    def _load(self) -> None:
        if not USER_DATA_FILE.exists():
            return
        try:
            data = json.loads(USER_DATA_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return

        favs = data.get("favorites", [])
        if isinstance(favs, list):
            self.favorites = {str(p) for p in favs}
        steam_path = data.get("steam_path")
        if isinstance(steam_path, str) and steam_path:
            self.steam_path = steam_path
        lang = data.get("language")
        if lang in ("schinese", "english"):
            self.language = lang
        sort = data.get("sidebar_sort")
        if sort in ("count", "name", "recent"):
            self.sidebar_sort = sort
        tile_size = data.get("tile_size")
        if isinstance(tile_size, int) and 160 <= tile_size <= 420:
            self.tile_size = tile_size

    def save(self) -> None:
        payload = {
            "favorites": sorted(self.favorites),
            "steam_path": self.steam_path,
            "language": self.language,
            "sidebar_sort": self.sidebar_sort,
            "tile_size": self.tile_size,
        }
        try:
            USER_DATA_FILE.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            pass

    def is_favorite(self, path_key: str) -> bool:
        return path_key in self.favorites

    def toggle_favorite(self, path_key: str) -> bool:
        if path_key in self.favorites:
            self.favorites.remove(path_key)
            self.save()
            return False
        self.favorites.add(path_key)
        self.save()
        return True

    def remove_favorite(self, path_key: str) -> None:
        if path_key in self.favorites:
            self.favorites.discard(path_key)
            self.save()
