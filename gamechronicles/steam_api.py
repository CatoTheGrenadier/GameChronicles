from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable

import requests

from .models import GameInfo

STORE_API = "https://store.steampowered.com/api/appdetails"
CACHE_DIR = Path.home() / ".gamechronicles" / "cache"
GAMES_CACHE = CACHE_DIR / "games.json"
RATE_LIMIT_SECONDS = 1.2
RETRY_COOLDOWN_SECONDS = 600


class SteamMetadataService:
    """Fetch and cache Steam Store metadata for app IDs without blocking startup."""

    def __init__(self, language: str = "schinese") -> None:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self.language = language
        self._cache: dict[str, dict] = self._load_cache()
        self._last_request = 0.0
        self._dirty = False
        self._session = requests.Session()
        self._session.headers.update(
            {"User-Agent": "GameChronicles/2.0 (personal screenshot viewer)"}
        )

    def _load_cache(self) -> dict[str, dict]:
        if GAMES_CACHE.exists():
            try:
                data = json.loads(GAMES_CACHE.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except (json.JSONDecodeError, OSError):
                pass
        return {}

    def save_cache(self) -> None:
        if not self._dirty:
            return
        try:
            GAMES_CACHE.write_text(
                json.dumps(self._cache, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            self._dirty = False
        except OSError:
            pass

    def _cache_key(self, app_id: int) -> str:
        return f"{app_id}:{self.language}"

    def _lookup_cached_entry(self, app_id: int) -> dict | None:
        lang_key = self._cache_key(app_id)
        if lang_key in self._cache:
            return self._cache[lang_key]
        if self.language == "english" and str(app_id) in self._cache:
            return self._cache[str(app_id)]
        return None

    def get_cached_game(
        self,
        app_id: int,
        local_name: str | None = None,
        local_header: Path | None = None,
        local_hero: Path | None = None,
    ) -> tuple[GameInfo, bool]:
        """Return immediately available GameInfo and whether remote fetch is still needed."""
        entry = self._lookup_cached_entry(app_id)
        if entry is not None:
            if entry.get("_failed"):
                # Allow retry after cooldown; use local fallback or any legacy cache meanwhile
                failed_at = entry.get("_failed_at", 0)
                needs_fetch = (time.time() - failed_at) > RETRY_COOLDOWN_SECONDS
                legacy = self._cache.get(str(app_id))
                if legacy and not legacy.get("_failed") and legacy.get("name"):
                    info = self._to_game_info(app_id, legacy)
                else:
                    info = GameInfo(
                        app_id=app_id,
                        name=local_name or f"App {app_id}",
                        is_fallback=(local_name is None),
                    )
            else:
                info = self._to_game_info(app_id, entry)
                # Upgrade old permanent fallback entries (name == "App {id}" without real data)
                if info.name == f"App {app_id}" and not entry.get("header_image") and not entry.get("short_description"):
                    if local_name:
                        info.name = local_name
                    info.is_fallback = True
                    needs_fetch = True
                else:
                    needs_fetch = False
        else:
            # Check if another language entry exists as instant temporary display while fetching
            legacy = self._cache.get(str(app_id))
            if legacy and not legacy.get("_failed") and legacy.get("name") and legacy.get("name") != f"App {app_id}":
                info = self._to_game_info(app_id, legacy)
            else:
                info = GameInfo(
                    app_id=app_id,
                    name=local_name or f"App {app_id}",
                    is_fallback=(local_name is None),
                )
            needs_fetch = True

        if local_header:
            info.local_header_path = local_header
        if local_hero:
            info.local_hero_path = local_hero
        return info, needs_fetch

    def _throttle(self) -> None:
        elapsed = time.time() - self._last_request
        if elapsed < RATE_LIMIT_SECONDS:
            time.sleep(RATE_LIMIT_SECONDS - elapsed)
        self._last_request = time.time()

    def fetch_game(
        self,
        app_id: int,
        local_name: str | None = None,
        local_header: Path | None = None,
        local_hero: Path | None = None,
    ) -> GameInfo | None:
        """Fetch metadata from Steam Store API; returns GameInfo on success, None on transient failure."""
        self._throttle()
        key = self._cache_key(app_id)
        try:
            resp = self._session.get(
                STORE_API,
                params={"appids": app_id, "l": self.language},
                timeout=12,
            )
            resp.raise_for_status()
            payload = resp.json().get(str(app_id), {})
            if payload.get("success") and payload.get("data"):
                data = payload["data"]
                self._cache[key] = data
                self._dirty = True
                info = self._to_game_info(app_id, data)
                info.local_header_path = local_header
                info.local_hero_path = local_hero
                return info

            # Store returned success=False (e.g. delisted / non-Steam / tool app)
            self._cache[key] = {
                "_failed": True,
                "_failed_at": time.time(),
                "_delisted": True,
            }
            self._dirty = True
            return None
        except (requests.RequestException, json.JSONDecodeError):
            self._cache[key] = {
                "_failed": True,
                "_failed_at": time.time(),
            }
            self._dirty = True
            return None

    def fetch_missing(
        self,
        app_ids: list[int],
        local_names: dict[int, str],
        local_assets: dict[int, tuple[Path | None, Path | None]],
        on_game_updated: Callable[[GameInfo], None],
        should_stop: Callable[[], bool] | None = None,
    ) -> None:
        fetched = 0
        for app_id in app_ids:
            if should_stop and should_stop():
                break
            header, hero = local_assets.get(app_id, (None, None))
            info = self.fetch_game(
                app_id,
                local_name=local_names.get(app_id),
                local_header=header,
                local_hero=hero,
            )
            if info is not None:
                on_game_updated(info)
            fetched += 1
            if fetched % 5 == 0:
                self.save_cache()
        self.save_cache()

    @staticmethod
    def _to_game_info(app_id: int, data: dict) -> GameInfo:
        genres = [g.get("description", "") for g in data.get("genres", []) if g.get("description")]
        release = data.get("release_date", {})
        release_date = release.get("date", "") if isinstance(release, dict) else str(release)

        return GameInfo(
            app_id=app_id,
            name=data.get("name", f"App {app_id}"),
            header_image=data.get("header_image", ""),
            capsule_image=data.get("capsule_image", "") or data.get("capsule_imagev5", ""),
            library_hero=data.get("library_hero", "") or data.get("background", ""),
            short_description=data.get("short_description", ""),
            developers=data.get("developers", []) or [],
            publishers=data.get("publishers", []) or [],
            release_date=release_date,
            genres=genres,
        )
