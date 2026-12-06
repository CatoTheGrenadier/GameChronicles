from __future__ import annotations

import os
import re
import winreg
from datetime import datetime
from pathlib import Path

from .models import Screenshot

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
STEAM_FILENAME_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})")
VDF_PATH_RE = re.compile(r'"path"\s+"([^"]+)"', re.IGNORECASE)
ACF_APPID_RE = re.compile(r'"appid"\s+"(\d+)"', re.IGNORECASE)
ACF_NAME_RE = re.compile(r'"name"\s+"([^"]+)"', re.IGNORECASE)


def find_steam_path() -> Path | None:
    """Locate the Steam installation directory on Windows."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam_path, _ = winreg.QueryValueEx(key, "SteamPath")
            path = Path(steam_path.replace("/", "\\"))
            if path.is_dir():
                return path
    except OSError:
        pass

    for candidate in (
        Path(r"C:\Program Files (x86)\Steam"),
        Path(r"C:\Program Files\Steam"),
        Path(r"D:\Steam"),
        Path(r"E:\Steam"),
    ):
        if candidate.is_dir():
            return candidate
    return None


def find_userdata_paths(steam_path: Path) -> list[Path]:
    userdata = steam_path / "userdata"
    if not userdata.is_dir():
        return []
    return sorted(p for p in userdata.iterdir() if p.is_dir() and p.name.isdigit())


def parse_screenshot_timestamp(stem: str, mtime: float) -> datetime:
    """Extract capture time from Steam filename or fall back to file mtime."""
    match = STEAM_FILENAME_RE.match(stem)
    if match:
        y, mo, d, h, mi, s = (int(g) for g in match.groups())
        try:
            return datetime(y, mo, d, h, mi, s)
        except ValueError:
            pass
    return datetime.fromtimestamp(mtime)


def scan_screenshots(steam_path: Path | None = None) -> list[Screenshot]:
    """Walk Steam userdata using os.scandir and collect every local screenshot."""
    root = steam_path or find_steam_path()
    if root is None:
        return []

    screenshots: list[Screenshot] = []
    for user_dir in find_userdata_paths(root):
        remote = user_dir / "760" / "remote"
        if not remote.is_dir():
            continue

        try:
            app_entries = list(os.scandir(remote))
        except OSError:
            continue

        for app_entry in app_entries:
            if not app_entry.is_dir() or not app_entry.name.isdigit():
                continue

            shots_dir = os.path.join(app_entry.path, "screenshots")
            if not os.path.isdir(shots_dir):
                continue

            app_id = int(app_entry.name)
            try:
                with os.scandir(shots_dir) as it:
                    for entry in it:
                        name = entry.name
                        dot = name.rfind(".")
                        if dot == -1 or name[dot:].lower() not in IMAGE_EXTENSIONS:
                            continue
                        if not entry.is_file():
                            continue
                        try:
                            stat = entry.stat()
                        except OSError:
                            continue
                        screenshots.append(
                            Screenshot(
                                app_id=app_id,
                                path=Path(entry.path),
                                taken_at=parse_screenshot_timestamp(name[:dot], stat.st_mtime),
                                file_size=stat.st_size,
                            )
                        )
            except OSError:
                continue

    screenshots.sort(key=lambda s: s.taken_at, reverse=True)
    return screenshots


def scan_local_game_names(steam_path: Path | None) -> dict[int, str]:
    """Read Steam libraryfolders.vdf and appmanifest_*.acf for instant offline names."""
    if not steam_path or not steam_path.is_dir():
        return {}

    libraries: list[Path] = [steam_path]
    vdf = steam_path / "steamapps" / "libraryfolders.vdf"
    if vdf.is_file():
        try:
            content = vdf.read_text(encoding="utf-8", errors="ignore")
            for match in VDF_PATH_RE.finditer(content):
                lib_path = Path(match.group(1).replace("\\\\", "\\"))
                if lib_path.is_dir() and lib_path not in libraries:
                    libraries.append(lib_path)
        except OSError:
            pass

    names: dict[int, str] = {}
    for lib in libraries:
        steamapps = lib / "steamapps"
        if not steamapps.is_dir():
            continue
        try:
            with os.scandir(steamapps) as it:
                for entry in it:
                    if not (entry.name.startswith("appmanifest_") and entry.name.endswith(".acf")):
                        continue
                    try:
                        text = Path(entry.path).read_text(encoding="utf-8", errors="ignore")
                    except OSError:
                        continue
                    id_match = ACF_APPID_RE.search(text)
                    name_match = ACF_NAME_RE.search(text)
                    if id_match and name_match:
                        names[int(id_match.group(1))] = name_match.group(1)
        except OSError:
            continue
    return names


def find_local_library_assets(
    steam_path: Path | None,
    app_ids: list[int],
    language: str = "schinese",
) -> dict[int, tuple[Path | None, Path | None]]:
    """Locate cached Steam header & library_hero images locally under appcache/librarycache."""
    assets: dict[int, tuple[Path | None, Path | None]] = {}
    if not steam_path:
        return assets

    cache_root = steam_path / "appcache" / "librarycache"
    if not cache_root.is_dir():
        return assets

    header_candidates = (
        [f"header_{language}.jpg", "library_header.jpg", "header.jpg"]
        if language != "english"
        else ["library_header.jpg", "header.jpg"]
    )
    hero_candidates = (
        [f"library_hero_{language}.jpg", "library_hero.jpg"]
        if language != "english"
        else ["library_hero.jpg"]
    )

    for app_id in app_ids:
        header_path: Path | None = None
        hero_path: Path | None = None

        app_dir = cache_root / str(app_id)
        if app_dir.is_dir():
            for fname in header_candidates:
                cand = app_dir / fname
                if cand.is_file():
                    header_path = cand
                    break
            for fname in hero_candidates:
                cand = app_dir / fname
                if cand.is_file():
                    hero_path = cand
                    break

        if header_path is None:
            legacy_header = cache_root / f"{app_id}_header.jpg"
            if legacy_header.is_file():
                header_path = legacy_header
        if hero_path is None:
            legacy_hero = cache_root / f"{app_id}_library_hero.jpg"
            if legacy_hero.is_file():
                hero_path = legacy_hero

        if header_path or hero_path:
            assets[app_id] = (header_path, hero_path)

    return assets
