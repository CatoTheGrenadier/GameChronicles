from __future__ import annotations

from PyQt6.QtCore import QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..models import GameInfo


def make_rounded_cover(pixmap: QPixmap, target_size: QSize, radius: int = 6) -> QPixmap:
    """Center-crop and anti-alias clip a QPixmap into a rounded rectangle."""
    if pixmap.isNull():
        return QPixmap()
    scaled = pixmap.scaled(
        target_size,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    x = max(0, (scaled.width() - target_size.width()) // 2)
    y = max(0, (scaled.height() - target_size.height()) // 2)
    cropped = scaled.copy(x, y, target_size.width(), target_size.height())

    out = QPixmap(target_size)
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, target_size.width(), target_size.height()), radius, radius)
    painter.setClipPath(path)
    painter.drawPixmap(0, 0, cropped)
    painter.end()
    return out


class ElidedLabel(QLabel):
    def __init__(self, text: str = "", parent=None) -> None:
        super().__init__(text, parent)
        self._full_text = text

    def setFullText(self, text: str) -> None:
        self._full_text = text
        self._update_elision()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_elision()

    def _update_elision(self) -> None:
        metrics = QFontMetrics(self.font())
        elided = metrics.elidedText(self._full_text, Qt.TextElideMode.ElideRight, max(20, self.width()))
        super().setText(elided)


class SidebarItem(QFrame):
    clicked = pyqtSignal(str)

    def __init__(
        self,
        item_id: str,
        title: str,
        count_text: str = "",
        icon_text: str = "",
        is_game: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.item_id = item_id
        self._is_game = is_game
        self.setObjectName("sidebarItem")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(44 if is_game else 36)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 10, 4)
        layout.setSpacing(10)

        self.accent = QFrame()
        self.accent.setObjectName("sidebarAccent")
        self.accent.setFixedSize(3, 18 if is_game else 16)
        layout.addWidget(self.accent)

        if is_game:
            self.poster = QLabel()
            self.poster.setFixedSize(44, 24)
            self.poster.setObjectName("sidebarPoster")
            self.poster.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(self.poster)
            self.icon_label = None
        else:
            self.poster = None
            self.icon_label = QLabel(icon_text)
            self.icon_label.setObjectName("sidebarIcon")
            self.icon_label.setFixedWidth(18)
            self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(self.icon_label)

        self.title_label = ElidedLabel(title)
        self.title_label.setObjectName("sidebarTitle")
        self.title_label.setTextFormat(Qt.TextFormat.PlainText)
        self.title_label.setMinimumWidth(0)
        self.title_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.title_label.setFullText(title)
        layout.addWidget(self.title_label, 1)

        self.count_label = QLabel(count_text)
        self.count_label.setObjectName("sidebarCount")
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if not count_text:
            self.count_label.hide()
        layout.addWidget(self.count_label)

        self.setToolTip(title)

    def set_title(self, title: str) -> None:
        self.title_label.setFullText(title)
        self.setToolTip(title)

    def set_count(self, count_text: str) -> None:
        self.count_label.setText(count_text)
        self.count_label.setVisible(bool(count_text))

    def set_poster(self, pixmap: QPixmap | None) -> None:
        if not self.poster:
            return
        if pixmap and not pixmap.isNull():
            rounded = make_rounded_cover(pixmap, QSize(44, 24), radius=5)
            self.poster.setPixmap(rounded)
        else:
            self.poster.clear()

    def set_active(self, active: bool) -> None:
        self.setProperty("active", active)
        self.accent.setProperty("active", active)
        self.style().unpolish(self)
        self.style().polish(self)
        self.style().unpolish(self.accent)
        self.style().polish(self.accent)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.item_id)
        super().mousePressEvent(event)


class Sidebar(QFrame):
    selection_changed = pyqtSignal(str)
    sort_changed = pyqtSignal(str)

    _SORT_CYCLE = [("count", "Shots ↓"), ("recent", "Recent"), ("name", "A-Z")]

    def __init__(self, initial_sort: str = "count", parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("sidebar")
        self._sort_mode = initial_sort
        self._games: list[GameInfo] = []
        self._items: dict[str, SidebarItem] = {}
        self._posters: dict[int, QPixmap] = {}
        self._active_id = "all"

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Brand header (aligned with 60px top bar and draggable)
        self.brand_row = QWidget()
        self.brand_row.setFixedHeight(60)
        brand_layout = QHBoxLayout(self.brand_row)
        brand_layout.setContentsMargins(16, 0, 14, 0)
        brand_layout.setSpacing(8)

        dot = QLabel("◆")
        dot.setObjectName("sidebarBrandMark")
        brand_layout.addWidget(dot)

        brand = QLabel("GameChronicles")
        brand.setObjectName("sidebarBrand")
        brand_layout.addWidget(brand, 1)
        root.addWidget(self.brand_row)

        # Scrollable nav area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setObjectName("sidebarScroll")

        container = QWidget()
        container.setObjectName("sidebarScrollContent")
        self._nav_layout = QVBoxLayout(container)
        self._nav_layout.setContentsMargins(10, 4, 10, 16)
        self._nav_layout.setSpacing(3)
        scroll.setWidget(container)
        root.addWidget(scroll, 1)

        self._add_section("LIBRARY")
        self._add_nav_item("all", "All Photos", icon_text="❖")
        self._add_nav_item("timeline", "Timeline", icon_text="◷")
        self._add_nav_item("favorites", "Favorites", icon_text="♥")

        # Games section header with sort toggle
        games_hdr = QWidget()
        hdr_layout = QHBoxLayout(games_hdr)
        hdr_layout.setContentsMargins(8, 16, 4, 4)
        hdr_layout.setSpacing(6)

        lbl = QLabel("GAMES")
        lbl.setObjectName("sidebarSection")
        lbl.setContentsMargins(0, 0, 0, 0)
        hdr_layout.addWidget(lbl)
        hdr_layout.addStretch()

        self.sort_btn = QPushButton(self._sort_label())
        self.sort_btn.setObjectName("sidebarSortBtn")
        self.sort_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sort_btn.setToolTip("Switch game sort order")
        self.sort_btn.clicked.connect(self._cycle_sort)
        hdr_layout.addWidget(self.sort_btn)
        self._nav_layout.addWidget(games_hdr)

        self._games_container = QWidget()
        self._games_layout = QVBoxLayout(self._games_container)
        self._games_layout.setContentsMargins(0, 0, 0, 0)
        self._games_layout.setSpacing(2)
        self._nav_layout.addWidget(self._games_container)
        self._nav_layout.addStretch()

        self.set_active("all")

    def _sort_label(self) -> str:
        for key, label in self._SORT_CYCLE:
            if key == self._sort_mode:
                return label
        return "Shots ↓"

    def _cycle_sort(self) -> None:
        keys = [k for k, _ in self._SORT_CYCLE]
        idx = (keys.index(self._sort_mode) + 1) % len(keys) if self._sort_mode in keys else 0
        self._sort_mode = keys[idx]
        self.sort_btn.setText(self._sort_label())
        self.set_games(self._games)
        self.sort_changed.emit(self._sort_mode)

    def _add_section(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("sidebarSection")
        self._nav_layout.addWidget(label)
        return label

    def _add_nav_item(self, item_id: str, title: str, icon_text: str = "") -> SidebarItem:
        item = SidebarItem(item_id, title, icon_text=icon_text, is_game=False)
        item.clicked.connect(self._on_item_clicked)
        self._nav_layout.addWidget(item)
        self._items[item_id] = item
        return item

    def update_library_counts(self, total_shots: int, fav_count: int) -> None:
        if "all" in self._items:
            self._items["all"].set_count(f"{total_shots:,}" if total_shots else "")
        if "favorites" in self._items:
            self._items["favorites"].set_count(f"{fav_count:,}" if fav_count else "")

    def set_games(self, games: list[GameInfo]) -> None:
        self._games = list(games)
        while self._games_layout.count():
            child = self._games_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self._items = {k: v for k, v in self._items.items() if not k.startswith("game:")}

        if self._sort_mode == "count":
            ordered = sorted(games, key=lambda g: (-g.screenshot_count, g.display_name.lower()))
        elif self._sort_mode == "recent":
            ordered = sorted(
                games,
                key=lambda g: g.latest_shot_at.timestamp() if g.latest_shot_at else 0.0,
                reverse=True,
            )
        else:
            ordered = sorted(games, key=lambda g: g.display_name.lower())

        for game in ordered:
            item_id = f"game:{game.app_id}"
            item = SidebarItem(
                item_id,
                game.display_name,
                count_text=f"{game.screenshot_count:,}",
                is_game=True,
            )
            item.clicked.connect(self._on_item_clicked)
            cached_poster = self._posters.get(game.app_id)
            if cached_poster and not cached_poster.isNull():
                item.set_poster(cached_poster)
            self._games_layout.addWidget(item)
            self._items[item_id] = item

        self.set_active(self._active_id)

    def update_game_title(self, game: GameInfo) -> None:
        item = self._items.get(f"game:{game.app_id}")
        if item:
            item.set_title(game.display_name)
            item.set_count(f"{game.screenshot_count:,}")

    def set_game_poster(self, app_id: int, pixmap: QPixmap) -> None:
        if pixmap and not pixmap.isNull():
            self._posters[app_id] = pixmap
        item = self._items.get(f"game:{app_id}")
        if item:
            item.set_poster(pixmap)

    def set_active(self, item_id: str) -> None:
        self._active_id = item_id
        for key, item in self._items.items():
            item.set_active(key == item_id)

    def _on_item_clicked(self, item_id: str) -> None:
        self.set_active(item_id)
        self.selection_changed.emit(item_id)
