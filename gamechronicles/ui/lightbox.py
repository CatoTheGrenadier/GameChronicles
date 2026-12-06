from __future__ import annotations

import subprocess
from typing import Callable

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QDesktopServices,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QWheelEvent,
)
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..models import GameInfo, Screenshot
from .image_loader import ImageLoader
from .sidebar import make_rounded_cover


class ZoomImageCanvas(QWidget):
    """Hardware-friendly image canvas supporting wheel zoom, drag pan, and double-click toggle."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self._loading = False
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        self._dragging = False
        self._last_pos = QPointF()
        self.setMouseTracking(True)

    def set_loading(self) -> None:
        self._pixmap = None
        self._loading = True
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()

    def set_pixmap(self, pixmap: QPixmap) -> None:
        self._pixmap = pixmap
        self._loading = False
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()

    def _fit_rect(self) -> QRectF:
        if not self._pixmap or self._pixmap.isNull():
            return QRectF()
        pw = float(self._pixmap.width())
        ph = float(self._pixmap.height())
        cw = max(1.0, float(self.width()) - 24.0)
        ch = max(1.0, float(self.height()) - 12.0)
        scale = min(cw / pw, ch / ph)
        w = pw * scale
        h = ph * scale
        return QRectF((self.width() - w) * 0.5, (self.height() - h) * 0.5, w, h)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        if self._loading or not self._pixmap or self._pixmap.isNull():
            if self._loading:
                painter.setPen(QColor("#6e7681"))
                painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Loading image…")
            painter.end()
            return

        base = self._fit_rect()
        w = base.width() * self._zoom
        h = base.height() * self._zoom
        cx = self.width() * 0.5 + self._pan.x()
        cy = self.height() * 0.5 + self._pan.y()
        target = QRectF(cx - w * 0.5, cy - h * 0.5, w, h)
        painter.drawPixmap(target, self._pixmap, QRectF(0, 0, self._pixmap.width(), self._pixmap.height()))
        painter.end()

    def wheelEvent(self, event: QWheelEvent) -> None:
        if not self._pixmap or self._pixmap.isNull():
            return
        delta = event.angleDelta().y()
        if delta == 0:
            return
        factor = 1.18 if delta > 0 else (1.0 / 1.18)
        new_zoom = max(1.0, min(6.0, self._zoom * factor))
        if abs(new_zoom - self._zoom) < 1e-4:
            return

        if new_zoom <= 1.02:
            self._zoom = 1.0
            self._pan = QPointF(0.0, 0.0)
            self.setCursor(Qt.CursorShape.ArrowCursor)
        else:
            cursor_offset = event.position() - QPointF(self.width() * 0.5, self.height() * 0.5)
            ratio = new_zoom / self._zoom
            self._pan = cursor_offset - (cursor_offset - self._pan) * ratio
            self._zoom = new_zoom
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.update()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if not self._pixmap or self._pixmap.isNull():
            return
        if self._zoom > 1.05:
            self._zoom = 1.0
            self._pan = QPointF(0.0, 0.0)
            self.setCursor(Qt.CursorShape.ArrowCursor)
        else:
            cursor_offset = event.position() - QPointF(self.width() * 0.5, self.height() * 0.5)
            self._zoom = 2.4
            self._pan = -cursor_offset * 1.4
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._zoom > 1.05:
            self._dragging = True
            self._last_pos = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging:
            delta = event.position() - self._last_pos
            self._last_pos = event.position()
            self._pan += delta
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._dragging:
            self._dragging = False
            self.setCursor(
                Qt.CursorShape.OpenHandCursor if self._zoom > 1.05 else Qt.CursorShape.ArrowCursor
            )
        super().mouseReleaseEvent(event)


class FilmstripBar(QWidget):
    """Lightweight painted thumbnail filmstrip at the bottom of the Lightbox."""

    index_selected = pyqtSignal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(64)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._shots: list[Screenshot] = []
        self._index = 0
        self._rects: list[tuple[int, QRectF]] = []

    def set_data(self, shots: list[Screenshot], index: int) -> None:
        self._shots = shots
        self._index = index
        self.update()

    def paintEvent(self, event) -> None:
        self._rects.clear()
        if len(self._shots) <= 1:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        thumb_w = 78.0
        thumb_h = 46.0
        gap = 8.0
        step = thumb_w + gap
        visible_half = int((self.width() * 0.5) // step) + 1
        start = max(0, self._index - visible_half)
        end = min(len(self._shots), self._index + visible_half + 1)

        center_x = self.width() * 0.5 - thumb_w * 0.5
        y = (self.height() - thumb_h) * 0.5

        for idx in range(start, end):
            x = center_x + (idx - self._index) * step
            rect = QRectF(x, y, thumb_w, thumb_h)
            self._rects.append((idx, rect))

            is_cur = idx == self._index
            path = QPainterPath()
            path.addRoundedRect(rect, 6, 6)

            painter.save()
            painter.setClipPath(path)
            painter.fillRect(rect, QColor("#151820"))

            pix = ImageLoader.request_thumbnail(self._shots[idx], lambda _k, _p: self.update())
            if pix and not pix.isNull():
                painter.setOpacity(1.0 if is_cur else 0.52)
                painter.drawPixmap(rect, pix, QRectF(0, 0, pix.width(), pix.height()))
            painter.restore()

            if is_cur:
                painter.setPen(QPen(QColor("#4f7cff"), 2.0))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
            else:
                painter.setPen(QPen(QColor(255, 255, 255, 25), 1.0))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(rect, 6, 6)

        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            for idx, rect in self._rects:
                if rect.contains(pos):
                    self.index_selected.emit(idx)
                    return
        super().mousePressEvent(event)


class Lightbox(QWidget):
    closed = pyqtSignal()
    favorite_toggled = pyqtSignal(object)
    delete_requested = pyqtSignal(object)
    open_game_requested = pyqtSignal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("lightbox")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.hide()

        self._shots: list[Screenshot] = []
        self._index = 0
        self._games: dict[int, GameInfo] = {}
        self._is_favorite_fn: Callable[[str], bool] = lambda _: False
        self._current_full_pixmap: QPixmap | None = None
        self._info_visible = True

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        image_area = QFrame()
        image_area.setObjectName("lightboxImageArea")
        image_area.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        image_layout = QVBoxLayout(image_area)
        image_layout.setContentsMargins(24, 18, 24, 14)
        image_layout.setSpacing(10)

        # Top HUD
        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)
        self.counter_label = QLabel()
        self.counter_label.setObjectName("lightboxCounter")
        top_bar.addWidget(self.counter_label)
        top_bar.addStretch()

        self.fav_btn = QPushButton("♡")
        self.fav_btn.setObjectName("lightboxHudBtn")
        self.fav_btn.setToolTip("Favorite (F)")
        self.fav_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fav_btn.clicked.connect(self._toggle_favorite)
        top_bar.addWidget(self.fav_btn)

        self.copy_btn = QPushButton("Copy")
        self.copy_btn.setObjectName("lightboxHudBtn")
        self.copy_btn.setToolTip("Copy image to clipboard (Ctrl+C)")
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.clicked.connect(self._copy_to_clipboard)
        top_bar.addWidget(self.copy_btn)

        self.info_btn = QPushButton("Info")
        self.info_btn.setObjectName("lightboxHudBtn")
        self.info_btn.setToolTip("Toggle details panel (I)")
        self.info_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.info_btn.clicked.connect(self.toggle_info_panel)
        top_bar.addWidget(self.info_btn)

        self.delete_btn = QPushButton("Delete")
        self.delete_btn.setObjectName("lightboxDangerBtn")
        self.delete_btn.setToolTip("Move to Recycle Bin (Del)")
        self.delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_btn.clicked.connect(self._request_delete)
        top_bar.addWidget(self.delete_btn)

        self.close_btn = QPushButton("✕")
        self.close_btn.setObjectName("lightboxClose")
        self.close_btn.setFixedSize(34, 34)
        self.close_btn.setToolTip("Close (Esc)")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.hide_lightbox)
        top_bar.addWidget(self.close_btn)
        image_layout.addLayout(top_bar)

        # Canvas + prev/next arrows
        nav_row = QHBoxLayout()
        nav_row.setSpacing(12)

        self.prev_btn = QPushButton("‹")
        self.prev_btn.setObjectName("lightboxNav")
        self.prev_btn.setFixedSize(44, 44)
        self.prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.prev_btn.clicked.connect(self.show_previous)

        self.canvas = ZoomImageCanvas()
        self.canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.canvas.setMinimumSize(400, 260)

        self.next_btn = QPushButton("›")
        self.next_btn.setObjectName("lightboxNav")
        self.next_btn.setFixedSize(44, 44)
        self.next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_btn.clicked.connect(self.show_next)

        nav_row.addWidget(self.prev_btn)
        nav_row.addWidget(self.canvas, 1)
        nav_row.addWidget(self.next_btn)
        image_layout.addLayout(nav_row, 1)

        # Bottom filmstrip
        self.filmstrip = FilmstripBar()
        self.filmstrip.index_selected.connect(self._jump_to)
        image_layout.addWidget(self.filmstrip)

        root.addWidget(image_area, 1)

        # Right info sidebar
        self.info_panel = QFrame()
        self.info_panel.setObjectName("lightboxInfo")
        self.info_panel.setFixedWidth(310)
        info_layout = QVBoxLayout(self.info_panel)
        info_layout.setContentsMargins(20, 22, 20, 20)
        info_layout.setSpacing(12)

        self.poster_label = QLabel()
        self.poster_label.setFixedSize(270, 126)
        self.poster_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.poster_label.setObjectName("lightboxPoster")
        info_layout.addWidget(self.poster_label)

        self.game_name = QLabel()
        self.game_name.setObjectName("lightboxGameName")
        self.game_name.setWordWrap(True)
        info_layout.addWidget(self.game_name)

        self.meta_label = QLabel()
        self.meta_label.setObjectName("lightboxMeta")
        self.meta_label.setWordWrap(True)
        info_layout.addWidget(self.meta_label)

        self.desc_scroll = QScrollArea()
        self.desc_scroll.setWidgetResizable(True)
        self.desc_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.desc_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.desc_scroll.setObjectName("lightboxDescScroll")
        self.desc_label = QLabel()
        self.desc_label.setWordWrap(True)
        self.desc_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.desc_label.setObjectName("lightboxDesc")
        self.desc_scroll.setWidget(self.desc_label)
        info_layout.addWidget(self.desc_scroll, 1)

        self.view_album_btn = QPushButton("View Game Album →")
        self.view_album_btn.setObjectName("lightboxAction")
        self.view_album_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.view_album_btn.clicked.connect(self._open_game_album)
        info_layout.addWidget(self.view_album_btn)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.open_file_btn = QPushButton("Explorer")
        self.open_file_btn.setObjectName("lightboxAction")
        self.open_file_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_file_btn.clicked.connect(self._open_in_explorer)
        btn_row.addWidget(self.open_file_btn)

        self.open_steam_btn = QPushButton("Steam")
        self.open_steam_btn.setObjectName("lightboxAction")
        self.open_steam_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_steam_btn.clicked.connect(self._open_in_steam)
        btn_row.addWidget(self.open_steam_btn)
        info_layout.addLayout(btn_row)

        root.addWidget(self.info_panel)

    def set_games(self, games: dict[int, GameInfo]) -> None:
        self._games = games

    def set_favorite_checker(self, fn: Callable[[str], bool]) -> None:
        self._is_favorite_fn = fn

    def open_at(self, screenshots: list[Screenshot], index: int) -> None:
        if not screenshots:
            return
        self._shots = list(screenshots)
        self._index = max(0, min(index, len(self._shots) - 1))
        self.show()
        self.raise_()
        self.setFocus()
        self._render()

    def remove_current_and_advance(self, removed_path_key: str) -> None:
        self._shots = [s for s in self._shots if s.path_key != removed_path_key]
        if not self._shots:
            self.hide_lightbox()
            return
        self._index = min(self._index, len(self._shots) - 1)
        self._render()

    def hide_lightbox(self) -> None:
        self.hide()
        self.closed.emit()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(7, 9, 12, 248))
        painter.end()

    def toggle_info_panel(self) -> None:
        self._info_visible = not self._info_visible
        self.info_panel.setVisible(self._info_visible)

    def show_previous(self) -> None:
        if self._index > 0:
            self._index -= 1
            self._render()

    def show_next(self) -> None:
        if self._index < len(self._shots) - 1:
            self._index += 1
            self._render()

    def _jump_to(self, idx: int) -> None:
        if 0 <= idx < len(self._shots) and idx != self._index:
            self._index = idx
            self._render()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not self.isVisible():
            return
        key = event.key()
        mods = event.modifiers()
        if key == Qt.Key.Key_Escape:
            self.hide_lightbox()
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_A):
            self.show_previous()
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_D):
            self.show_next()
        elif key == Qt.Key.Key_F:
            self._toggle_favorite()
        elif key == Qt.Key.Key_I:
            self.toggle_info_panel()
        elif key == Qt.Key.Key_Delete:
            self._request_delete()
        elif key == Qt.Key.Key_C and (mods & Qt.KeyboardModifier.ControlModifier):
            self._copy_to_clipboard()
        else:
            super().keyPressEvent(event)

    def _render(self) -> None:
        if not self._shots:
            return
        shot = self._shots[self._index]
        self._current_full_pixmap = None

        cached = ImageLoader.request_full_image(shot.path, self._on_full_image_loaded)
        if cached and not cached.isNull():
            self._apply_full_pixmap(shot, cached)
        else:
            self.canvas.set_loading()
            self._update_counter(shot, None)

        # Preload neighbors in background for instant next/prev switching
        neighbors = []
        for offset in (-1, 1, 2):
            ni = self._index + offset
            if 0 <= ni < len(self._shots):
                neighbors.append(self._shots[ni].path)
        if neighbors:
            ImageLoader.preload_full_images(neighbors)

        self.prev_btn.setEnabled(self._index > 0)
        self.next_btn.setEnabled(self._index < len(self._shots) - 1)
        self.filmstrip.set_data(self._shots, self._index)
        self._update_favorite_button()

        game = self._games.get(shot.app_id)
        if game:
            self.game_name.setText(game.display_name)
            meta_parts = []
            if game.developers:
                meta_parts.append(", ".join(game.developers))
            if game.release_date:
                meta_parts.append(game.release_date)
            if game.genres:
                meta_parts.append(" · ".join(game.genres))
            self.meta_label.setText("\n".join(meta_parts))
            self.desc_label.setText(game.short_description or "No description available.")
            self.poster_label.clear()
            poster = ImageLoader.request_poster(
                game.app_id,
                game.poster_url,
                game.local_header_path,
                lambda pix, aid=game.app_id: self._on_poster_loaded(aid, pix),
            )
            if poster:
                self._on_poster_loaded(game.app_id, poster)
        else:
            self.game_name.setText(f"App {shot.app_id}")
            self.meta_label.setText("")
            self.desc_label.setText("")
            self.poster_label.clear()

    def _on_full_image_loaded(self, path_key: str, pixmap: QPixmap) -> None:
        if not self._shots:
            return
        cur = self._shots[self._index]
        if cur.path_key != path_key:
            return
        self._apply_full_pixmap(cur, pixmap)

    def _apply_full_pixmap(self, shot: Screenshot, pixmap: QPixmap) -> None:
        self._current_full_pixmap = pixmap
        self.canvas.set_pixmap(pixmap)
        self._update_counter(shot, pixmap)

    def _update_counter(self, shot: Screenshot, pixmap: QPixmap | None) -> None:
        size_mb = shot.file_size / (1024 * 1024)
        parts = [
            f"{self._index + 1} / {len(self._shots)}",
            shot.taken_at.strftime("%Y-%m-%d  %H:%M"),
        ]
        if pixmap and not pixmap.isNull():
            parts.append(f"{pixmap.width()} × {pixmap.height()}")
        if shot.file_size > 0:
            parts.append(f"{size_mb:.1f} MB" if size_mb >= 0.1 else f"{shot.file_size // 1024} KB")
        self.counter_label.setText("   ·   ".join(parts))

    def _on_poster_loaded(self, app_id: int, pixmap: QPixmap) -> None:
        if not self._shots or self._shots[self._index].app_id != app_id:
            return
        self.poster_label.setPixmap(make_rounded_cover(pixmap, QSize(270, 126), radius=10))

    def _update_favorite_button(self) -> None:
        if not self._shots:
            return
        is_fav = self._is_favorite_fn(self._shots[self._index].path_key)
        self.fav_btn.setText("♥ Favorited" if is_fav else "♡ Favorite")
        self.fav_btn.setProperty("active", is_fav)
        self.fav_btn.style().unpolish(self.fav_btn)
        self.fav_btn.style().polish(self.fav_btn)

    def _toggle_favorite(self) -> None:
        if not self._shots:
            return
        self.favorite_toggled.emit(self._shots[self._index])
        self._update_favorite_button()

    def _copy_to_clipboard(self) -> None:
        pix = self._current_full_pixmap
        if pix is None or pix.isNull():
            if not self._shots:
                return
            pix = QPixmap(str(self._shots[self._index].path))
        if not pix.isNull():
            QApplication.clipboard().setPixmap(pix)
            self.copy_btn.setText("Copied!")
            QTimer.singleShot(1200, lambda: self.copy_btn.setText("Copy"))

    def _request_delete(self) -> None:
        if not self._shots:
            return
        shot = self._shots[self._index]
        reply = QMessageBox.question(
            self,
            "Move to Recycle Bin",
            f"Move \"{shot.filename}\" to the Windows Recycle Bin?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.delete_requested.emit(shot)

    def _open_game_album(self) -> None:
        if not self._shots:
            return
        app_id = self._shots[self._index].app_id
        self.hide_lightbox()
        self.open_game_requested.emit(app_id)

    def _open_in_explorer(self) -> None:
        if not self._shots:
            return
        subprocess.run(["explorer", "/select,", str(self._shots[self._index].path)], check=False)

    def _open_in_steam(self) -> None:
        if not self._shots:
            return
        QDesktopServices.openUrl(QUrl(f"steam://nav/games/details/{self._shots[self._index].app_id}"))
