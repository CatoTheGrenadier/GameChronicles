from __future__ import annotations

import hashlib
import os
from collections import OrderedDict
from io import BytesIO
from pathlib import Path
from typing import Callable

import requests
from PIL import Image
from PyQt6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, pyqtSignal
from PyQt6.QtGui import QImage, QImageReader, QPixmap

from ..models import Screenshot

THUMB_DIR = Path.home() / ".gamechronicles" / "thumbnails"
THUMB_BOX = (480, 300)
POSTER_DIR = Path.home() / ".gamechronicles" / "posters"
HERO_DIR = Path.home() / ".gamechronicles" / "heroes"

_MAX_THUMB_RAM = 700
_MAX_ART_RAM = 140
_MAX_FULL_RAM = 8


class _ImageSignals(QObject):
    finished = pyqtSignal(str, QImage)
    failed = pyqtSignal(str)


class _ThumbnailWorker(QRunnable):
    def __init__(self, screenshot: Screenshot, generation: int, gen_getter: Callable[[], int]) -> None:
        super().__init__()
        self.screenshot = screenshot
        self.generation = generation
        self._gen_getter = gen_getter
        self.signals = _ImageSignals()

    def run(self) -> None:
        key = self.screenshot.path_key
        if self.generation != self._gen_getter():
            self.signals.failed.emit(key)
            return

        try:
            stat = self.screenshot.path.stat()
            digest = hashlib.md5(f"{key}:{stat.st_mtime_ns}".encode()).hexdigest()
            cached = THUMB_DIR / f"{digest}_v2.jpg"

            if cached.exists():
                image = QImage(str(cached))
                if not image.isNull():
                    self.signals.finished.emit(key, image)
                    return

            THUMB_DIR.mkdir(parents=True, exist_ok=True)
            with Image.open(self.screenshot.path) as img:
                # Use draft decoding for large JPEGs before LANCZOS downscale
                if img.format == "JPEG" and (img.width > THUMB_BOX[0] * 2 or img.height > THUMB_BOX[1] * 2):
                    img.draft("RGB", (THUMB_BOX[0] * 2, THUMB_BOX[1] * 2))
                img.thumbnail(THUMB_BOX, Image.Resampling.LANCZOS)
                if img.mode != "RGB":
                    img = img.convert("RGB")
                img.save(cached, "JPEG", quality=88)

            image = QImage(str(cached))
            if not image.isNull():
                self.signals.finished.emit(key, image)
            else:
                self.signals.failed.emit(key)
        except OSError:
            self.signals.failed.emit(key)


class _ArtworkWorker(QRunnable):
    _session: requests.Session | None = None

    @classmethod
    def _get_session(cls) -> requests.Session:
        if cls._session is None:
            cls._session = requests.Session()
            cls._session.headers.update({"User-Agent": "GameChronicles/2.0"})
        return cls._session

    def __init__(
        self,
        cache_key: str,
        disk_path: Path,
        url: str,
        local_source: Path | None,
        max_size: tuple[int, int],
    ) -> None:
        super().__init__()
        self.cache_key = cache_key
        self.disk_path = disk_path
        self.url = url
        self.local_source = local_source
        self.max_size = max_size
        self.signals = _ImageSignals()

    def run(self) -> None:
        try:
            if self.local_source and self.local_source.is_file():
                image = QImage(str(self.local_source))
                if not image.isNull():
                    if image.width() > self.max_size[0] or image.height() > self.max_size[1]:
                        image = image.scaled(
                            self.max_size[0],
                            self.max_size[1],
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                    self.signals.finished.emit(self.cache_key, image)
                    return

            if self.disk_path.exists():
                image = QImage(str(self.disk_path))
                if not image.isNull():
                    self.signals.finished.emit(self.cache_key, image)
                    return

            if not self.url:
                self.signals.failed.emit(self.cache_key)
                return

            self.disk_path.parent.mkdir(parents=True, exist_ok=True)
            resp = self._get_session().get(self.url, timeout=12)
            resp.raise_for_status()
            with Image.open(BytesIO(resp.content)) as img:
                img.thumbnail(self.max_size, Image.Resampling.LANCZOS)
                if img.mode != "RGB":
                    img = img.convert("RGB")
                img.save(self.disk_path, "JPEG", quality=90)

            image = QImage(str(self.disk_path))
            if not image.isNull():
                self.signals.finished.emit(self.cache_key, image)
            else:
                self.signals.failed.emit(self.cache_key)
        except (OSError, requests.RequestException):
            self.signals.failed.emit(self.cache_key)


class _FullImageWorker(QRunnable):
    def __init__(self, path: Path) -> None:
        super().__init__()
        self.path = path
        self.signals = _ImageSignals()

    def run(self) -> None:
        key = str(self.path)
        try:
            reader = QImageReader(key)
            reader.setAutoTransform(True)
            image = reader.read()
            if not image.isNull():
                self.signals.finished.emit(key, image)
            else:
                self.signals.failed.emit(key)
        except Exception:
            self.signals.failed.emit(key)


class _LRUPixmapCache:
    def __init__(self, max_items: int) -> None:
        self._max_items = max_items
        self._data: OrderedDict[str, QPixmap] = OrderedDict()

    def get(self, key: str) -> QPixmap | None:
        pix = self._data.get(key)
        if pix is not None:
            self._data.move_to_end(key)
        return pix

    def put(self, key: str, pixmap: QPixmap) -> None:
        if pixmap.isNull():
            return
        self._data[key] = pixmap
        self._data.move_to_end(key)
        while len(self._data) > self._max_items:
            self._data.popitem(last=False)

    def remove(self, key: str) -> None:
        self._data.pop(key, None)


class _MainThreadDispatcher(QObject):
    """Lives on the GUI thread so all QPixmap conversions execute safely on the main thread."""

    def on_thumb_finished(self, key: str, image: QImage) -> None:
        ImageLoader._on_thumb_finished(key, image)

    def on_thumb_failed(self, key: str) -> None:
        ImageLoader._on_thumb_failed(key)

    def on_art_finished(self, key: str, image: QImage) -> None:
        ImageLoader._on_art_finished(key, image)

    def on_art_failed(self, key: str) -> None:
        ImageLoader._on_art_failed(key)

    def on_full_finished(self, key: str, image: QImage) -> None:
        ImageLoader._on_full_finished(key, image)

    def on_full_failed(self, key: str) -> None:
        ImageLoader._on_full_failed(key)


class ImageLoader:
    """Thread-safe async image loader using QImage in workers + main-thread QPixmap LRU caches."""

    _pool = QThreadPool.globalInstance()
    _pool_configured = False
    _dispatcher: _MainThreadDispatcher | None = None
    _generation = 0

    _thumb_cache = _LRUPixmapCache(_MAX_THUMB_RAM)
    _art_cache = _LRUPixmapCache(_MAX_ART_RAM)
    _full_cache = _LRUPixmapCache(_MAX_FULL_RAM)

    _pending_thumbs: dict[str, list[Callable[[str, QPixmap], None]]] = {}
    _pending_art: dict[str, list[Callable[[QPixmap], None]]] = {}
    _pending_full: dict[str, list[Callable[[str, QPixmap], None]]] = {}

    @classmethod
    def _ensure_pool(cls) -> _MainThreadDispatcher:
        if not cls._pool_configured:
            cls._pool.setMaxThreadCount(min(6, max(2, os.cpu_count() or 4)))
            cls._pool_configured = True
        if cls._dispatcher is None:
            cls._dispatcher = _MainThreadDispatcher()
        return cls._dispatcher

    @classmethod
    def bump_generation(cls) -> None:
        cls._generation += 1
        cls._pending_thumbs.clear()

    @classmethod
    def get_cached_thumbnail(cls, path_key: str) -> QPixmap | None:
        return cls._thumb_cache.get(path_key)

    @classmethod
    def request_thumbnail(cls, screenshot: Screenshot, on_ready: Callable[[str, QPixmap], None]) -> QPixmap | None:
        key = screenshot.path_key
        cached = cls._thumb_cache.get(key)
        if cached is not None:
            return cached

        if key in cls._pending_thumbs:
            cls._pending_thumbs[key].append(on_ready)
            return None

        dispatcher = cls._ensure_pool()
        cls._pending_thumbs[key] = [on_ready]
        gen = cls._generation
        worker = _ThumbnailWorker(screenshot, gen, lambda: cls._generation)
        worker.signals.finished.connect(dispatcher.on_thumb_finished, Qt.ConnectionType.QueuedConnection)
        worker.signals.failed.connect(dispatcher.on_thumb_failed, Qt.ConnectionType.QueuedConnection)
        cls._pool.start(worker)
        return None

    @classmethod
    def _on_thumb_finished(cls, key: str, image: QImage) -> None:
        pixmap = QPixmap.fromImage(image)
        cls._thumb_cache.put(key, pixmap)
        callbacks = cls._pending_thumbs.pop(key, [])
        for cb in callbacks:
            cb(key, pixmap)

    @classmethod
    def _on_thumb_failed(cls, key: str) -> None:
        cls._pending_thumbs.pop(key, None)

    @classmethod
    def request_poster(
        cls,
        app_id: int,
        url: str,
        local_source: Path | None,
        on_ready: Callable[[QPixmap], None],
    ) -> QPixmap | None:
        cache_key = f"poster:{app_id}"
        return cls._request_artwork(
            cache_key,
            POSTER_DIR / f"{app_id}.jpg",
            url,
            local_source,
            (460, 215),
            on_ready,
        )

    @classmethod
    def request_hero(
        cls,
        app_id: int,
        url: str,
        local_source: Path | None,
        on_ready: Callable[[QPixmap], None],
    ) -> QPixmap | None:
        cache_key = f"hero:{app_id}"
        return cls._request_artwork(
            cache_key,
            HERO_DIR / f"{app_id}.jpg",
            url,
            local_source,
            (1920, 620),
            on_ready,
        )

    @classmethod
    def _request_artwork(
        cls,
        cache_key: str,
        disk_path: Path,
        url: str,
        local_source: Path | None,
        max_size: tuple[int, int],
        on_ready: Callable[[QPixmap], None],
    ) -> QPixmap | None:
        cached = cls._art_cache.get(cache_key)
        if cached is not None:
            return cached

        if cache_key in cls._pending_art:
            cls._pending_art[cache_key].append(on_ready)
            return None

        dispatcher = cls._ensure_pool()
        cls._pending_art[cache_key] = [on_ready]
        worker = _ArtworkWorker(cache_key, disk_path, url, local_source, max_size)
        worker.signals.finished.connect(dispatcher.on_art_finished, Qt.ConnectionType.QueuedConnection)
        worker.signals.failed.connect(dispatcher.on_art_failed, Qt.ConnectionType.QueuedConnection)
        cls._pool.start(worker)
        return None

    @classmethod
    def _on_art_finished(cls, key: str, image: QImage) -> None:
        pixmap = QPixmap.fromImage(image)
        cls._art_cache.put(key, pixmap)
        callbacks = cls._pending_art.pop(key, [])
        for cb in callbacks:
            cb(pixmap)

    @classmethod
    def _on_art_failed(cls, key: str) -> None:
        cls._pending_art.pop(key, None)

    @classmethod
    def request_full_image(cls, path: Path, on_ready: Callable[[str, QPixmap], None]) -> QPixmap | None:
        key = str(path)
        cached = cls._full_cache.get(key)
        if cached is not None:
            return cached

        if key in cls._pending_full:
            cls._pending_full[key].append(on_ready)
            return None

        dispatcher = cls._ensure_pool()
        cls._pending_full[key] = [on_ready]
        worker = _FullImageWorker(path)
        worker.signals.finished.connect(dispatcher.on_full_finished, Qt.ConnectionType.QueuedConnection)
        worker.signals.failed.connect(dispatcher.on_full_failed, Qt.ConnectionType.QueuedConnection)
        cls._pool.start(worker)
        return None

    @classmethod
    def preload_full_images(cls, paths: list[Path]) -> None:
        for path in paths:
            key = str(path)
            if cls._full_cache.get(key) is not None or key in cls._pending_full:
                continue
            dispatcher = cls._ensure_pool()
            cls._pending_full[key] = []
            worker = _FullImageWorker(path)
            worker.signals.finished.connect(dispatcher.on_full_finished, Qt.ConnectionType.QueuedConnection)
            worker.signals.failed.connect(dispatcher.on_full_failed, Qt.ConnectionType.QueuedConnection)
            cls._pool.start(worker)

    @classmethod
    def _on_full_finished(cls, key: str, image: QImage) -> None:
        pixmap = QPixmap.fromImage(image)
        cls._full_cache.put(key, pixmap)
        callbacks = cls._pending_full.pop(key, [])
        for cb in callbacks:
            cb(key, pixmap)

    @classmethod
    def _on_full_failed(cls, key: str) -> None:
        cls._pending_full.pop(key, None)

    @classmethod
    def evict_path(cls, path_key: str) -> None:
        cls._thumb_cache.remove(path_key)
        cls._full_cache.remove(path_key)

    @staticmethod
    def scale_to_fit(pixmap: QPixmap, size: QSize) -> QPixmap:
        return pixmap.scaled(
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
