from __future__ import annotations

import subprocess
from pathlib import Path

from PyQt6.QtCore import QRect, QSize, Qt, QUrl
from PyQt6.QtGui import QColor, QDesktopServices, QLinearGradient, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..models import GameInfo
from .image_loader import ImageLoader
from .sidebar import make_rounded_cover


class GameHeroBanner(QWidget):
    """Atmospheric game header banner with blurred/gradient hero art and quick actions."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._game: GameInfo | None = None
        self._hero_pixmap: QPixmap | None = None
        self._shots_dir: Path | None = None
        self.setFixedHeight(216)

        root = QHBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 22)
        root.setSpacing(20)

        self.cover_label = QLabel()
        self.cover_label.setFixedSize(196, 92)
        self.cover_label.setObjectName("heroCover")
        self.cover_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.cover_label, 0, Qt.AlignmentFlag.AlignVCenter)

        info_col = QVBoxLayout()
        info_col.setSpacing(6)
        info_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.title_label = QLabel()
        self.title_label.setObjectName("heroTitle")
        self.title_label.setWordWrap(True)
        info_col.addWidget(self.title_label)

        self.meta_label = QLabel()
        self.meta_label.setObjectName("heroMeta")
        info_col.addWidget(self.meta_label)

        self.tags_row = QHBoxLayout()
        self.tags_row.setContentsMargins(0, 2, 0, 2)
        self.tags_row.setSpacing(6)
        self._tag_widgets: list[QLabel] = []
        info_col.addLayout(self.tags_row)

        self.desc_label = QLabel()
        self.desc_label.setObjectName("heroDesc")
        self.desc_label.setWordWrap(True)
        self.desc_label.setMaximumHeight(40)
        info_col.addWidget(self.desc_label)

        root.addLayout(info_col, 1)

        actions_col = QVBoxLayout()
        actions_col.setSpacing(8)
        actions_col.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)

        self.steam_btn = QPushButton("Open in Steam")
        self.steam_btn.setObjectName("heroActionBtn")
        self.steam_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.steam_btn.clicked.connect(self._open_in_steam)
        actions_col.addWidget(self.steam_btn)

        self.folder_btn = QPushButton("Open Folder")
        self.folder_btn.setObjectName("heroActionBtn")
        self.folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.folder_btn.clicked.connect(self._open_folder)
        actions_col.addWidget(self.folder_btn)

        root.addLayout(actions_col)

    def set_game(self, game: GameInfo, shots_count: int, total_bytes: int, shots_dir: Path | None) -> None:
        self._game = game
        self._hero_pixmap = None
        self._shots_dir = shots_dir
        self.folder_btn.setEnabled(shots_dir is not None and shots_dir.is_dir())

        self.title_label.setText(game.display_name)

        size_mb = total_bytes / (1024 * 1024)
        size_text = f"{size_mb:.1f} MB" if size_mb < 1024 else f"{size_mb / 1024:.2f} GB"
        meta_parts: list[str] = []
        if game.developers:
            meta_parts.append(", ".join(game.developers[:2]))
        if game.release_date:
            meta_parts.append(game.release_date)
        meta_parts.append(f"{shots_count:,} photos · {size_text}")
        self.meta_label.setText("  ·  ".join(meta_parts))

        for w in self._tag_widgets:
            self.tags_row.removeWidget(w)
            w.deleteLater()
        self._tag_widgets.clear()
        # Clear trailing stretch if present
        while self.tags_row.count():
            item = self.tags_row.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        for genre in game.genres[:5]:
            pill = QLabel(genre)
            pill.setObjectName("heroTag")
            self.tags_row.addWidget(pill)
            self._tag_widgets.append(pill)
        self.tags_row.addStretch()

        desc = game.short_description.strip()
        if len(desc) > 155:
            desc = desc[:152].rstrip() + "…"
        self.desc_label.setText(desc)
        self.desc_label.setVisible(bool(desc))

        self.cover_label.clear()
        poster = ImageLoader.request_poster(
            game.app_id,
            game.poster_url,
            game.local_header_path,
            lambda pix, aid=game.app_id: self._on_poster_loaded(aid, pix),
        )
        if poster:
            self._on_poster_loaded(game.app_id, poster)

        hero = ImageLoader.request_hero(
            game.app_id,
            game.hero_url,
            game.local_hero_path,
            lambda pix, aid=game.app_id: self._on_hero_loaded(aid, pix),
        )
        if hero:
            self._on_hero_loaded(game.app_id, hero)
        self.update()

    def _on_poster_loaded(self, app_id: int, pixmap: QPixmap) -> None:
        if not self._game or self._game.app_id != app_id:
            return
        self.cover_label.setPixmap(make_rounded_cover(pixmap, QSize(196, 92), radius=10))

    def _on_hero_loaded(self, app_id: int, pixmap: QPixmap) -> None:
        if not self._game or self._game.app_id != app_id:
            return
        self._hero_pixmap = pixmap
        self.update()

    def _open_in_steam(self) -> None:
        if self._game:
            QDesktopServices.openUrl(QUrl(f"steam://nav/games/details/{self._game.app_id}"))

    def _open_folder(self) -> None:
        if self._shots_dir and self._shots_dir.is_dir():
            subprocess.run(["explorer", str(self._shots_dir)], check=False)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        rect = self.rect()
        painter.fillRect(rect, QColor("#0b0d10"))

        if self._hero_pixmap and not self._hero_pixmap.isNull():
            scaled = self._hero_pixmap.scaled(
                rect.size(),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            sx = max(0, (scaled.width() - rect.width()) // 2)
            sy = max(0, (scaled.height() - rect.height()) // 3)
            painter.setOpacity(0.48)
            painter.drawPixmap(rect, scaled, QRect(sx, sy, rect.width(), rect.height()))
            painter.setOpacity(1.0)

        # Left-to-right readability scrim
        h_grad = QLinearGradient(0, 0, rect.width(), 0)
        h_grad.setColorAt(0.0, QColor(11, 13, 16, 215))
        h_grad.setColorAt(0.55, QColor(11, 13, 16, 150))
        h_grad.setColorAt(1.0, QColor(11, 13, 16, 190))
        painter.fillRect(rect, h_grad)

        # Top-to-bottom fade into main grid background
        v_grad = QLinearGradient(0, 0, 0, rect.height())
        v_grad.setColorAt(0.0, QColor(11, 13, 16, 40))
        v_grad.setColorAt(0.6, QColor(11, 13, 16, 120))
        v_grad.setColorAt(1.0, QColor(11, 13, 16, 255))
        painter.fillRect(rect, v_grad)

        # Subtle bottom divider
        painter.fillRect(28, rect.height() - 1, max(0, rect.width() - 56), 1, QColor("#1a1e26"))
        painter.end()
