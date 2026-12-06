# GameChronicles

Browse your Steam screenshots like a photo library — organized by game and time, with game artwork and details from the Steam Store API.

## Features

- **Auto-detects Steam** via the Windows registry (or set a custom path)
- **Scans all local screenshots** from `userdata/*/760/remote/*/screenshots/`
- **Browse by game** — sidebar albums with cover art, name, and shot count
- **Timeline view** — grouped by month/year
- **Lightbox viewer** — full-size preview with game poster, description, and keyboard navigation
- **Steam Store metadata** — fetches name, header image, description, genres, and more (cached locally)
- **Search** — filter by game name or filename

## Requirements

- Windows 10/11
- Python 3.10+
- Steam with screenshots saved locally

## Setup

```powershell
cd F:\#Projects\GameChronicles
pip install -r requirements.txt
```

## Run (developer)

```powershell
cd F:\#Projects\GameChronicles
pip install -r requirements.txt
python main.py
```

Or double-click `run.bat`.

## Run (executable — no Python needed)

A standalone Windows app is built to:

```
dist\GameChronicles.exe
```

Double-click it to launch. You can move this file anywhere (Desktop, Start menu, etc.).

### Rebuild the executable

```powershell
build.bat
```

Or manually:

```powershell
pip install pyinstaller
python -m PyInstaller GameChronicles.spec --noconfirm --clean
```

The first launch may take a few seconds while Windows extracts the bundled runtime.

## Screenshot location

Steam stores screenshots at:

```
{Steam}\userdata\{UserID}\760\remote\{AppID}\screenshots\
```

The app reads this path automatically. If Steam is installed in a non-standard location, use **Set Steam Path** in the app.

## Cache

Game metadata and thumbnails are cached under:

```
%USERPROFILE%\.gamechronicles\
```

## Controls

| Action | Key / Control |
|--------|----------------|
| Open photo | Click thumbnail |
| Next / Previous | `→` / `←` or `D` / `A` |
| Close lightbox | `Esc` |
| Show file in Explorer | Button in lightbox panel |

## Notes

- Steam Store API is rate-limited (~1 request every 1.5s). First load may take a moment if you have screenshots from many games.
- Metadata is cached after the first fetch, so subsequent launches are fast.
