from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QEvent, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..models import GameInfo, Screenshot, TimelineGroup
from ..steam_api import SteamMetadataService
from ..steam_scanner import (
    find_local_library_assets,
    find_steam_path,
    scan_local_game_names,
    scan_screenshots,
)
from ..user_data import UserDataStore
from .image_loader import THUMB_DIR, ImageLoader
from .lightbox import Lightbox
from .photo_grid import PhotoGrid
from .sidebar import Sidebar
from .styles import STYLESHEET
from .win_utils import apply_dark_titlebar, move_to_recycle_bin


class LoadWorker(QThread):
    initial_ready = pyqtSignal(list, dict, int)
    sync_progress = pyqtSignal(int, int)
    game_updated = pyqtSignal(object)
    sync_finished = pyqtSignal()

    def __init__(self, steam_path: Path | None, language: str) -> None:
        super().__init__()
        self.steam_path = steam_path
        self.language = language
        self._stop_requested = False

    def request_stop(self) -> None:
        self._stop_requested = True

    def run(self) -> None:
        screenshots = scan_screenshots(self.steam_path)
        local_names = scan_local_game_names(self.steam_path)

        counts: dict[int, int] = defaultdict(int)
        latest: dict[int, datetime] = {}
        for shot in screenshots:
            counts[shot.app_id] += 1
            if shot.app_id not in latest or shot.taken_at > latest[shot.app_id]:
                latest[shot.app_id] = shot.taken_at

        app_ids = sorted(counts.keys(), key=lambda aid: counts[aid], reverse=True)
        local_assets = find_local_library_assets(self.steam_path, app_ids, self.language)

        api = SteamMetadataService(language=self.language)
        games: dict[int, GameInfo] = {}
        missing_ids: list[int] = []

        for app_id in app_ids:
            header, hero = local_assets.get(app_id, (None, None))
            info, needs_fetch = api.get_cached_game(
                app_id,
                local_name=local_names.get(app_id),
                local_header=header,
                local_hero=hero,
            )
            info.screenshot_count = counts[app_id]
            info.latest_shot_at = latest.get(app_id)
            games[app_id] = info
            # Skip Steam Store API for 64-bit non-Steam shortcut AppIDs
            if needs_fetch and app_id <= 0xFFFFFFFF:
                missing_ids.append(app_id)

        self.initial_ready.emit(screenshots, games, len(missing_ids))

        if not missing_ids or self._stop_requested:
            self.sync_finished.emit()
            return

        total = len(missing_ids)
        for idx, app_id in enumerate(missing_ids):
            if self._stop_requested:
                break
            self.sync_progress.emit(idx + 1, total)
            header, hero = local_assets.get(app_id, (None, None))
            info = api.fetch_game(
                app_id,
                local_name=local_names.get(app_id),
                local_header=header,
                local_hero=hero,
            )
            if info is not None:
                info.screenshot_count = counts[app_id]
                info.latest_shot_at = latest.get(app_id)
                self.game_updated.emit(info)
            if (idx + 1) % 5 == 0:
                api.save_cache()

        api.save_cache()
        self.sync_finished.emit()


class MainWindow(QMainWindow):
    _RESIZE_MARGIN = 6

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("GameChronicles")
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
        )
        self.resize(1360, 880)
        self.setMinimumSize(920, 600)
        self.setStyleSheet(STYLESHEET)

        self.prefs = UserDataStore()
        saved_steam = Path(self.prefs.steam_path) if self.prefs.steam_path else None
        self._steam_path = saved_steam if (saved_steam and saved_steam.is_dir()) else find_steam_path()

        self._screenshots: list[Screenshot] = []
        self._games: dict[int, GameInfo] = {}
        self._current_view = "all"
        self._current_shots: list[Screenshot] = []
        self._sort_desc = True
        self._worker: LoadWorker | None = None
        self._dark_applied = False

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(180)
        self._search_timer.timeout.connect(self._execute_search)

        central = QWidget()
        central.setObjectName("centralRoot")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.sidebar = Sidebar(initial_sort=self.prefs.sidebar_sort)
        self.sidebar.setFixedWidth(254)
        self.sidebar.selection_changed.connect(self._on_sidebar_selection)
        self.sidebar.sort_changed.connect(self._on_sidebar_sort_changed)
        root.addWidget(self.sidebar)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        self.top_bar = self._build_top_bar()
        content_layout.addWidget(self.top_bar)

        self.grid = PhotoGrid()
        self.grid.set_tile_size(self.prefs.tile_size)
        self.grid.set_favorite_checker(self.prefs.is_favorite)
        self.grid.photo_clicked.connect(self._on_photo_clicked)
        self.grid.favorite_toggled.connect(self._on_favorite_toggled)
        content_layout.addWidget(self.grid, 1)

        root.addWidget(content, 1)

        self.lightbox = Lightbox(self)
        self.lightbox.setGeometry(self.rect())
        self.lightbox.set_favorite_checker(self.prefs.is_favorite)
        self.lightbox.closed.connect(self.setFocus)
        self.lightbox.favorite_toggled.connect(self._on_favorite_toggled)
        self.lightbox.delete_requested.connect(self._on_delete_screenshot)
        self.lightbox.open_game_requested.connect(self._jump_to_game)

        search_shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        search_shortcut.activated.connect(self._focus_search)

        self._drag_widgets: set[QWidget] = {
            self.top_bar,
            self.view_title,
            self.view_subtitle,
            self.sidebar.brand_row,
            *self.sidebar.brand_row.findChildren(QLabel),
        }
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

        self._start_load()

    def _build_top_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("topBar")
        bar.setFixedHeight(60)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(28, 0, 14, 0)
        layout.setSpacing(10)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        title_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.view_title = QLabel("All Photos")
        self.view_title.setObjectName("viewTitle")
        title_col.addWidget(self.view_title)

        self.view_subtitle = QLabel("Scanning…")
        self.view_subtitle.setObjectName("viewSubtitle")
        title_col.addWidget(self.view_subtitle)
        layout.addLayout(title_col)

        self.sync_pill = QLabel("")
        self.sync_pill.setObjectName("syncPill")
        self.sync_pill.setFixedHeight(26)
        self.sync_pill.hide()
        layout.addWidget(self.sync_pill, 0, Qt.AlignmentFlag.AlignVCenter)

        layout.addStretch()

        self.search_box = QLineEdit()
        self.search_box.setObjectName("searchBox")
        self.search_box.setPlaceholderText("Search games or filenames… (Ctrl+K)")
        self.search_box.setClearButtonEnabled(True)
        self.search_box.textChanged.connect(self._on_search_text_changed)
        layout.addWidget(self.search_box)

        self.size_slider = QSlider(Qt.Orientation.Horizontal)
        self.size_slider.setObjectName("sizeSlider")
        self.size_slider.setRange(170, 390)
        self.size_slider.setValue(self.prefs.tile_size)
        self.size_slider.setToolTip("Adjust thumbnail size")
        self.size_slider.valueChanged.connect(self._on_tile_size_changed)
        layout.addWidget(self.size_slider)

        self.sort_order_btn = QPushButton("Newest")
        self.sort_order_btn.setObjectName("ghostButton")
        self.sort_order_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sort_order_btn.setToolTip("Toggle chronological order")
        self.sort_order_btn.clicked.connect(self._toggle_sort_order)
        layout.addWidget(self.sort_order_btn)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setObjectName("ghostButton")
        refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_btn.setToolTip("Rescan local screenshots")
        refresh_btn.clicked.connect(self._start_load)
        layout.addWidget(refresh_btn)

        menu_btn = QToolButton()
        menu_btn.setObjectName("menuButton")
        menu_btn.setText("⋯")
        menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        menu_btn.setToolTip("Settings")

        menu = QMenu(menu_btn)
        action_steam = menu.addAction("Set Steam folder…")
        action_steam.triggered.connect(self._choose_steam_path)

        lang_menu = menu.addMenu("Metadata Language")
        self._lang_zh_action = lang_menu.addAction("简体中文 (schinese)")
        self._lang_zh_action.setCheckable(True)
        self._lang_en_action = lang_menu.addAction("English (english)")
        self._lang_en_action.setCheckable(True)
        self._sync_lang_checks()
        self._lang_zh_action.triggered.connect(lambda: self._set_language("schinese"))
        self._lang_en_action.triggered.connect(lambda: self._set_language("english"))

        action_clear_thumbs = menu.addAction("Clear thumbnail cache")
        action_clear_thumbs.triggered.connect(self._clear_thumb_cache)

        menu.addSeparator()
        self._path_action = menu.addAction(
            f"Steam: {self._steam_path}" if self._steam_path else "Steam: not found"
        )
        self._path_action.setEnabled(False)
        menu_btn.setMenu(menu)
        layout.addWidget(menu_btn)

        min_btn = QPushButton("─")
        min_btn.setObjectName("winCtrlBtn")
        min_btn.setToolTip("Minimize")
        min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        min_btn.clicked.connect(self.showMinimized)
        layout.addWidget(min_btn)

        self.max_btn = QPushButton("□")
        self.max_btn.setObjectName("winCtrlBtn")
        self.max_btn.setToolTip("Maximize")
        self.max_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.max_btn.clicked.connect(self._toggle_maximize)
        layout.addWidget(self.max_btn)

        close_btn = QPushButton("✕")
        close_btn.setObjectName("winCloseBtn")
        close_btn.setToolTip("Close")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.close)
        layout.addWidget(close_btn)

        return bar

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
            self.max_btn.setText("□")
            self.max_btn.setToolTip("Maximize")
        else:
            self.showMaximized()
            self.max_btn.setText("❐")
            self.max_btn.setToolTip("Restore")

    def _sync_lang_checks(self) -> None:
        self._lang_zh_action.setChecked(self.prefs.language == "schinese")
        self._lang_en_action.setChecked(self.prefs.language == "english")

    def _set_language(self, lang: str) -> None:
        if lang == self.prefs.language:
            self._sync_lang_checks()
            return
        self.prefs.language = lang
        self.prefs.save()
        self._sync_lang_checks()
        self._start_load()

    def _clear_thumb_cache(self) -> None:
        removed = 0
        if THUMB_DIR.is_dir():
            for f in THUMB_DIR.iterdir():
                if f.is_file():
                    try:
                        f.unlink()
                        removed += 1
                    except OSError:
                        pass
        ImageLoader.bump_generation()
        self.grid.refresh_current_tiles()
        QMessageBox.information(self, "Cache Cleared", f"Removed {removed:,} cached thumbnail files.")

    def _choose_steam_path(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select Steam Folder")
        if path:
            self._steam_path = Path(path)
            self.prefs.steam_path = path
            self.prefs.save()
            self._path_action.setText(f"Steam: {path}")
            self._start_load()

    def _focus_search(self) -> None:
        if self.lightbox.isVisible():
            return
        self.search_box.setFocus()
        self.search_box.selectAll()

    def _on_tile_size_changed(self, value: int) -> None:
        self.prefs.tile_size = value
        self.prefs.save()
        self.grid.set_tile_size(value)

    def _on_sidebar_sort_changed(self, sort_mode: str) -> None:
        self.prefs.sidebar_sort = sort_mode
        self.prefs.save()

    def _toggle_sort_order(self) -> None:
        self._sort_desc = not self._sort_desc
        self.sort_order_btn.setText("Newest" if self._sort_desc else "Oldest")
        if self.search_box.text().strip():
            self._execute_search()
        else:
            self._render_current_view()

    def _start_load(self) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.request_stop()
            self._worker.wait(1000)

        self.sync_pill.setText("Scanning…")
        self.sync_pill.show()

        self._worker = LoadWorker(self._steam_path, self.prefs.language)
        self._worker.initial_ready.connect(self._on_initial_ready)
        self._worker.sync_progress.connect(self._on_sync_progress)
        self._worker.game_updated.connect(self._on_game_updated)
        self._worker.sync_finished.connect(self._on_sync_finished)
        self._worker.start()

    def _on_initial_ready(
        self,
        screenshots: list[Screenshot],
        games: dict[int, GameInfo],
        missing_count: int,
    ) -> None:
        self._screenshots = screenshots
        self._games = games
        self.grid.set_games_lookup(games)
        self.lightbox.set_games(games)

        if not screenshots:
            self.sync_pill.hide()
            self.view_title.setText("No Photos")
            self.view_subtitle.setText("Check your Steam folder in settings (⋯)")
            self.sidebar.set_games([])
            self.sidebar.update_library_counts(0, 0)
            self.grid.show_screenshots(
                [],
                empty_title="No Steam screenshots found",
                empty_hint="Open settings (⋯) to set your Steam installation folder.",
            )
            if not self._steam_path:
                QMessageBox.warning(
                    self,
                    "Steam Not Found",
                    "Could not locate Steam. Open the menu (⋯) and set your Steam folder.",
                )
            return

        self._refresh_sidebar_counts()
        self.sidebar.set_games(list(games.values()))
        for game in games.values():
            self._load_sidebar_poster(game)

        if missing_count > 0:
            self.sync_pill.setText(f"Syncing {missing_count} games…")
            self.sync_pill.show()
        else:
            self.sync_pill.hide()

        self._render_current_view()

    def _on_sync_progress(self, current: int, total: int) -> None:
        self.sync_pill.setText(f"Syncing {current}/{total}…")
        self.sync_pill.show()

    def _on_game_updated(self, info: GameInfo) -> None:
        self._games[info.app_id] = info
        self.grid.set_games_lookup(self._games)
        self.lightbox.set_games(self._games)
        self.sidebar.update_game_title(info)
        self._load_sidebar_poster(info)

        if self._current_view == f"game:{info.app_id}":
            self._render_current_view()
        else:
            self.grid.refresh_current_tiles()

    def _on_sync_finished(self) -> None:
        self.sync_pill.hide()

    def _load_sidebar_poster(self, game: GameInfo) -> None:
        pix = ImageLoader.request_poster(
            game.app_id,
            game.poster_url,
            game.local_header_path,
            lambda p, aid=game.app_id: self.sidebar.set_game_poster(aid, p),
        )
        if pix:
            self.sidebar.set_game_poster(game.app_id, pix)

    def _refresh_sidebar_counts(self) -> None:
        fav_count = sum(1 for s in self._screenshots if self.prefs.is_favorite(s.path_key))
        self.sidebar.update_library_counts(len(self._screenshots), fav_count)

    def _ordered(self, shots: list[Screenshot]) -> list[Screenshot]:
        if self._sort_desc:
            return list(shots)
        return list(reversed(shots))

    def _on_sidebar_selection(self, item_id: str) -> None:
        self._current_view = item_id
        if self.search_box.text():
            self.search_box.blockSignals(True)
            self.search_box.clear()
            self.search_box.blockSignals(False)
        self._render_current_view()

    def _jump_to_game(self, app_id: int) -> None:
        item_id = f"game:{app_id}"
        self.sidebar.set_active(item_id)
        self._on_sidebar_selection(item_id)

    def _render_current_view(self) -> None:
        total = len(self._screenshots)
        game_count = len(self._games)

        if self._current_view == "all":
            self._current_shots = self._ordered(self._screenshots)
            self.view_title.setText("All Photos")
            self.view_subtitle.setText(f"{total:,} photos · {game_count} games")
            self.grid.show_screenshots(self._current_shots, show_game_name=True)
        elif self._current_view == "timeline":
            self._current_shots = self._ordered(self._screenshots)
            groups = self._build_timeline_groups(self._current_shots)
            self.view_title.setText("Timeline")
            self.view_subtitle.setText(f"{total:,} photos by month")
            self.grid.show_timeline(groups)
        elif self._current_view == "favorites":
            favs = [s for s in self._screenshots if self.prefs.is_favorite(s.path_key)]
            self._current_shots = self._ordered(favs)
            self.view_title.setText("Favorites")
            self.view_subtitle.setText(f"{len(self._current_shots):,} starred photos")
            self.grid.show_screenshots(
                self._current_shots,
                show_game_name=True,
                empty_title="No favorite screenshots yet",
                empty_hint="Hover any photo and click ♡, or press F inside the viewer.",
            )
        elif self._current_view.startswith("game:"):
            app_id = int(self._current_view.split(":")[1])
            shots = [s for s in self._screenshots if s.app_id == app_id]
            self._current_shots = self._ordered(shots)
            game = self._games.get(app_id) or GameInfo(app_id, f"App {app_id}")
            self.view_title.setText(game.display_name)
            self.view_subtitle.setText(f"{len(self._current_shots):,} photos")
            self.grid.show_screenshots(
                self._current_shots,
                show_game_name=False,
                hero_game=game,
            )

        self.grid.scroll_to_top()

    def _build_timeline_groups(self, screenshots: list[Screenshot]) -> list[TimelineGroup]:
        buckets: dict[tuple[int, int], list[Screenshot]] = defaultdict(list)
        for shot in screenshots:
            buckets[(shot.taken_at.year, shot.taken_at.month)].append(shot)

        groups: list[TimelineGroup] = []
        for year, month in sorted(buckets.keys(), reverse=self._sort_desc):
            label = datetime(year, month, 1).strftime("%B %Y")
            groups.append(
                TimelineGroup(
                    label=label,
                    year=year,
                    month=month,
                    screenshots=buckets[(year, month)],
                )
            )
        return groups

    def _on_search_text_changed(self, text: str) -> None:
        if not text.strip():
            self._search_timer.stop()
            self._render_current_view()
            return
        self._search_timer.start()

    def _execute_search(self) -> None:
        raw = self.search_box.text().strip()
        query = raw.lower()
        if not query:
            self._render_current_view()
            return

        filtered = [
            s
            for s in self._ordered(self._screenshots)
            if query in s.filename.lower()
            or query in self._games.get(s.app_id, GameInfo(s.app_id, "")).display_name.lower()
        ]
        self._current_shots = filtered
        self.view_title.setText("Search")
        self.view_subtitle.setText(f'{len(filtered):,} results for "{raw}"')
        self.grid.show_screenshots(
            filtered,
            show_game_name=True,
            empty_title="No matching screenshots",
            empty_hint=f'Nothing matched "{raw}".',
        )

    def _on_favorite_toggled(self, screenshot: Screenshot) -> None:
        self.prefs.toggle_favorite(screenshot.path_key)
        self._refresh_sidebar_counts()
        if self._current_view == "favorites" and not self.search_box.text().strip():
            self._render_current_view()
        else:
            self.grid.refresh_current_tiles()

    def _on_delete_screenshot(self, screenshot: Screenshot) -> None:
        if not move_to_recycle_bin(screenshot.path):
            QMessageBox.warning(
                self,
                "Delete Failed",
                f"Could not move \"{screenshot.filename}\" to the Recycle Bin.",
            )
            return

        # Clean up Steam's companion thumbnail if present
        steam_thumb = screenshot.path.parent / "thumbnails" / screenshot.filename
        if steam_thumb.is_file():
            move_to_recycle_bin(steam_thumb)

        ImageLoader.evict_path(screenshot.path_key)
        self.prefs.remove_favorite(screenshot.path_key)
        self._screenshots = [s for s in self._screenshots if s.path_key != screenshot.path_key]
        self._current_shots = [s for s in self._current_shots if s.path_key != screenshot.path_key]

        game = self._games.get(screenshot.app_id)
        if game:
            game.screenshot_count = max(0, game.screenshot_count - 1)
            self.sidebar.update_game_title(game)

        self._refresh_sidebar_counts()
        self.lightbox.remove_current_and_advance(screenshot.path_key)
        if self.search_box.text().strip():
            self._execute_search()
        else:
            self._render_current_view()

    def _on_photo_clicked(self, screenshot: Screenshot) -> None:
        try:
            index = self._current_shots.index(screenshot)
        except ValueError:
            index = 0
        self.lightbox.setGeometry(self.rect())
        self.lightbox.open_at(self._current_shots, index)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "lightbox"):
            self.lightbox.setGeometry(self.rect())

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._dark_applied:
            apply_dark_titlebar(self)
            self._dark_applied = True

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, "max_btn"):
            if self.isMaximized():
                self.max_btn.setText("❐")
                self.max_btn.setToolTip("Restore")
            else:
                self.max_btn.setText("□")
                self.max_btn.setToolTip("Maximize")

    def _edges_at(self, global_pos) -> Qt.Edge:
        if self.isMaximized() or self.lightbox.isVisible():
            return Qt.Edge(0)
        pos = self.mapFromGlobal(global_pos)
        m = self._RESIZE_MARGIN
        edges = Qt.Edge(0)
        if pos.x() <= m:
            edges |= Qt.Edge.LeftEdge
        elif pos.x() >= self.width() - m:
            edges |= Qt.Edge.RightEdge
        if pos.y() <= m:
            edges |= Qt.Edge.TopEdge
        elif pos.y() >= self.height() - m:
            edges |= Qt.Edge.BottomEdge
        return edges

    def eventFilter(self, obj, event) -> bool:
        etype = event.type()
        if etype in (
            QEvent.Type.MouseMove,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.MouseButtonDblClick,
        ):
            if isinstance(obj, QWidget) and obj.window() is self:
                gpos = event.globalPosition().toPoint()
                edges = self._edges_at(gpos)

                if etype == QEvent.Type.MouseMove and event.buttons() == Qt.MouseButton.NoButton:
                    if edges:
                        if edges in (
                            Qt.Edge.TopEdge | Qt.Edge.LeftEdge,
                            Qt.Edge.BottomEdge | Qt.Edge.RightEdge,
                        ):
                            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
                        elif edges in (
                            Qt.Edge.TopEdge | Qt.Edge.RightEdge,
                            Qt.Edge.BottomEdge | Qt.Edge.LeftEdge,
                        ):
                            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
                        elif edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge):
                            self.setCursor(Qt.CursorShape.SizeHorCursor)
                        else:
                            self.setCursor(Qt.CursorShape.SizeVerCursor)
                    elif self.cursor().shape() in (
                        Qt.CursorShape.SizeFDiagCursor,
                        Qt.CursorShape.SizeBDiagCursor,
                        Qt.CursorShape.SizeHorCursor,
                        Qt.CursorShape.SizeVerCursor,
                    ):
                        self.unsetCursor()

                elif etype == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                    if edges and self.windowHandle():
                        self.windowHandle().startSystemResize(edges)
                        return True
                    if obj in self._drag_widgets and self.windowHandle():
                        self.windowHandle().startSystemMove()
                        return True

                elif etype == QEvent.Type.MouseButtonDblClick and event.button() == Qt.MouseButton.LeftButton:
                    if obj in self._drag_widgets and not edges:
                        self._toggle_maximize()
                        return True

        return super().eventFilter(obj, event)

    def keyPressEvent(self, event) -> None:
        if self.lightbox.isVisible():
            self.lightbox.keyPressEvent(event)
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        if self._worker and self._worker.isRunning():
            self._worker.request_stop()
            self._worker.wait(800)
        super().closeEvent(event)
