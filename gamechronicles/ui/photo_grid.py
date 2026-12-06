from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import QAbstractScrollArea, QFrame

from ..models import GameInfo, Screenshot, TimelineGroup
from .hero_banner import GameHeroBanner
from .image_loader import ImageLoader

MARGIN_X = 28
MARGIN_TOP = 18
MARGIN_BOTTOM = 32
GRID_GAP = 14
HEADER_HEIGHT = 38
TILE_RADIUS = 10


@dataclass
class _TileItem:
    shot: Screenshot
    rect: QRectF


@dataclass
class _HeaderRow:
    y_top: int
    height: int
    title: str
    subtitle: str


@dataclass
class _TileRow:
    y_top: int
    height: int
    items: list[_TileItem]


class PhotoGrid(QAbstractScrollArea):
    """Virtualized 60fps screenshot gallery painted directly with QPainter."""

    photo_clicked = pyqtSignal(object)
    favorite_toggled = pyqtSignal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("photoGrid")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setMouseTracking(True)
        self.verticalScrollBar().setSingleStep(36)

        self._sections: list[tuple[str, str, list[Screenshot]]] = []
        self._rows: list[_HeaderRow | _TileRow] = []
        self._row_bottoms: list[int] = []
        self._total_height = 0
        self._target_tile_w = 260
        self._show_game_in_overlay = True
        self._games: dict[int, GameInfo] = {}
        self._is_favorite_fn: Callable[[str], bool] = lambda _: False

        self._hovered_key: str | None = None
        self._hovered_heart = False
        self._empty_title = "No screenshots here"
        self._empty_hint = "Try another album or set your Steam folder in settings (⋯)."

        self.hero_banner = GameHeroBanner(self.viewport())
        self.hero_banner.hide()
        self._hero_visible = False

        self.verticalScrollBar().valueChanged.connect(self._on_scroll)

    def set_games_lookup(self, games: dict[int, GameInfo]) -> None:
        self._games = games
        self.viewport().update()

    def set_favorite_checker(self, fn: Callable[[str], bool]) -> None:
        self._is_favorite_fn = fn

    def set_tile_size(self, width: int) -> None:
        clamped = max(160, min(420, width))
        if clamped != self._target_tile_w:
            self._target_tile_w = clamped
            self._rebuild_layout()
            self.viewport().update()

    def show_screenshots(
        self,
        screenshots: list[Screenshot],
        title: str = "",
        subtitle: str = "",
        show_game_name: bool = True,
        hero_game: GameInfo | None = None,
        empty_title: str = "No screenshots here",
        empty_hint: str = "Try another album or check your Steam folder in settings (⋯).",
    ) -> None:
        ImageLoader.bump_generation()
        self._show_game_in_overlay = show_game_name
        self._empty_title = empty_title
        self._empty_hint = empty_hint
        self._hovered_key = None
        self._hovered_heart = False

        if hero_game is not None:
            total_bytes = sum(s.file_size for s in screenshots)
            shots_dir: Path | None = screenshots[0].path.parent if screenshots else None
            self.hero_banner.set_game(hero_game, len(screenshots), total_bytes, shots_dir)
            self.hero_banner.show()
            self._hero_visible = True
        else:
            self.hero_banner.hide()
            self._hero_visible = False

        if screenshots:
            self._sections = [(title, subtitle, screenshots)]
        else:
            self._sections = []

        self._rebuild_layout()
        self.verticalScrollBar().setValue(0)
        self._position_hero()
        self.viewport().update()

    def show_timeline(self, groups: list[TimelineGroup]) -> None:
        ImageLoader.bump_generation()
        self._show_game_in_overlay = True
        self._empty_title = "No screenshots yet"
        self._empty_hint = "Take screenshots in Steam and click Refresh."
        self._hovered_key = None
        self._hovered_heart = False
        self.hero_banner.hide()
        self._hero_visible = False

        self._sections = [
            (g.label, self._count_label(len(g.screenshots)), g.screenshots)
            for g in groups
            if g.screenshots
        ]
        self._rebuild_layout()
        self.verticalScrollBar().setValue(0)
        self.viewport().update()

    def refresh_current_tiles(self) -> None:
        self.viewport().update()

    def scroll_to_top(self) -> None:
        self.verticalScrollBar().setValue(0)

    def _on_scroll(self, _value: int) -> None:
        self._position_hero()
        self.viewport().update()

    def _position_hero(self) -> None:
        if not self._hero_visible:
            return
        scroll_y = self.verticalScrollBar().value()
        w = self.viewport().width()
        h = self.hero_banner.height()
        self.hero_banner.setGeometry(0, -scroll_y, w, h)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._rebuild_layout()
        self._position_hero()
        self.viewport().update()

    def _rebuild_layout(self) -> None:
        self._rows.clear()
        self._row_bottoms.clear()

        vp_w = max(320, self.viewport().width())
        vp_h = max(200, self.viewport().height())
        avail_w = max(200, vp_w - 2 * MARGIN_X)

        cols = max(2, int((avail_w + GRID_GAP) // (self._target_tile_w + GRID_GAP)))
        tile_w = (avail_w - (cols - 1) * GRID_GAP) / cols
        tile_h = max(90, round(tile_w * 9 / 16))

        y = (self.hero_banner.height() + 14) if self._hero_visible else MARGIN_TOP

        for title, subtitle, shots in self._sections:
            if title:
                row = _HeaderRow(y_top=y, height=HEADER_HEIGHT, title=title, subtitle=subtitle)
                self._rows.append(row)
                self._row_bottoms.append(y + HEADER_HEIGHT)
                y += HEADER_HEIGHT

            for idx in range(0, len(shots), cols):
                chunk = shots[idx : idx + cols]
                items: list[_TileItem] = []
                for col_i, shot in enumerate(chunk):
                    x = MARGIN_X + col_i * (tile_w + GRID_GAP)
                    items.append(_TileItem(shot=shot, rect=QRectF(x, y, tile_w, tile_h)))
                t_row = _TileRow(y_top=y, height=tile_h, items=items)
                self._rows.append(t_row)
                self._row_bottoms.append(y + tile_h)
                y += tile_h + GRID_GAP

            if shots:
                y += 12

        self._total_height = y + MARGIN_BOTTOM
        vbar = self.verticalScrollBar()
        vbar.setPageStep(vp_h)
        vbar.setRange(0, max(0, self._total_height - vp_h))

    def paintEvent(self, event) -> None:
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        vp_rect = self.viewport().rect()
        painter.fillRect(vp_rect, QColor("#0b0d10"))

        scroll_y = self.verticalScrollBar().value()

        if not self._rows:
            self._paint_empty_state(painter, vp_rect, scroll_y)
            painter.end()
            return

        y_start = scroll_y
        y_end = scroll_y + vp_rect.height()
        first_idx = bisect_left(self._row_bottoms, y_start)

        painter.translate(0, -scroll_y)

        for i in range(first_idx, len(self._rows)):
            row = self._rows[i]
            if row.y_top > y_end:
                break
            if isinstance(row, _HeaderRow):
                self._paint_header(painter, row)
            else:
                self._paint_tile_row(painter, row)

        painter.end()

    def _paint_empty_state(self, painter: QPainter, vp_rect, scroll_y: int) -> None:
        top_offset = (self.hero_banner.height() - scroll_y) if self._hero_visible else 0
        area = vp_rect.adjusted(40, max(0, top_offset), -40, 0)

        title_font = QFont(self.font())
        title_font.setPointSize(13)
        title_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(title_font)
        painter.setPen(QColor("#8b949e"))
        painter.drawText(area.adjusted(0, -14, 0, -14), Qt.AlignmentFlag.AlignCenter, self._empty_title)

        hint_font = QFont(self.font())
        hint_font.setPointSize(10)
        painter.setFont(hint_font)
        painter.setPen(QColor("#525965"))
        painter.drawText(area.adjusted(0, 18, 0, 18), Qt.AlignmentFlag.AlignCenter, self._empty_hint)

    def _paint_header(self, painter: QPainter, row: _HeaderRow) -> None:
        title_font = QFont(self.font())
        title_font.setPointSize(12)
        title_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(title_font)
        painter.setPen(QColor("#f0f3f7"))

        text_rect = QRectF(MARGIN_X, row.y_top, 600, row.height - 6)
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, row.title)

        if row.subtitle:
            fm = QFontMetrics(title_font)
            title_w = fm.horizontalAdvance(row.title)
            sub_font = QFont(self.font())
            sub_font.setPointSize(10)
            painter.setFont(sub_font)
            painter.setPen(QColor("#6e7681"))
            sub_rect = QRectF(MARGIN_X + title_w + 12, row.y_top, 300, row.height - 6)
            painter.drawText(sub_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, row.subtitle)

    def _paint_tile_row(self, painter: QPainter, row: _TileRow) -> None:
        for item in row.items:
            self._paint_tile(painter, item)

    def _paint_tile(self, painter: QPainter, item: _TileItem) -> None:
        rect = item.rect
        shot = item.shot
        is_hovered = shot.path_key == self._hovered_key
        is_fav = self._is_favorite_fn(shot.path_key)

        path = QPainterPath()
        path.addRoundedRect(rect, TILE_RADIUS, TILE_RADIUS)

        painter.save()
        painter.setClipPath(path)

        # Card base fill
        painter.fillRect(rect, QColor("#13161c"))

        pixmap = ImageLoader.request_thumbnail(shot, self._on_thumbnail_loaded)
        if pixmap and not pixmap.isNull():
            src_rect = self._center_crop_source(pixmap, rect)
            painter.drawPixmap(rect, pixmap, src_rect)
        else:
            # Subtle loading shimmer placeholder
            painter.fillRect(rect, QColor("#14171e"))

        # Bottom gradient overlay on hover
        if is_hovered:
            scrim_h = min(56.0, rect.height() * 0.45)
            scrim_rect = QRectF(rect.left(), rect.bottom() - scrim_h, rect.width(), scrim_h)
            grad = QLinearGradient(0, scrim_rect.top(), 0, scrim_rect.bottom())
            grad.setColorAt(0.0, QColor(8, 10, 14, 0))
            grad.setColorAt(0.45, QColor(8, 10, 14, 150))
            grad.setColorAt(1.0, QColor(8, 10, 14, 230))
            painter.fillRect(scrim_rect, grad)

            # Text info inside scrim
            text_left = rect.left() + 10
            text_w = rect.width() - 20
            if self._show_game_in_overlay:
                game = self._games.get(shot.app_id)
                g_name = game.display_name if game else f"App {shot.app_id}"
                g_font = QFont(self.font())
                g_font.setPointSize(9)
                g_font.setWeight(QFont.Weight.DemiBold)
                painter.setFont(g_font)
                painter.setPen(QColor("#f3f4f6"))
                elided_name = QFontMetrics(g_font).elidedText(
                    g_name, Qt.TextElideMode.ElideRight, int(text_w)
                )
                painter.drawText(
                    QRectF(text_left, rect.bottom() - 36, text_w, 16),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    elided_name,
                )

            t_font = QFont(self.font())
            t_font.setPointSize(8)
            painter.setFont(t_font)
            painter.setPen(QColor("#b8c0cc"))
            painter.drawText(
                QRectF(text_left, rect.bottom() - 20, text_w, 15),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                shot.taken_at.strftime("%Y-%m-%d  %H:%M"),
            )

        # Top-right favorite heart badge
        if is_fav or is_hovered:
            heart_rect = self._heart_rect(rect)
            bg_alpha = 205 if (is_hovered and self._hovered_heart) else 155
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(12, 14, 18, bg_alpha))
            painter.drawEllipse(heart_rect)

            h_font = QFont(self.font())
            h_font.setPointSize(10)
            painter.setFont(h_font)
            painter.setPen(QColor("#ff4d6d") if is_fav else QColor("#d1d5db"))
            painter.drawText(heart_rect, Qt.AlignmentFlag.AlignCenter, "♥" if is_fav else "♡")

        painter.restore()

        # Crisp border (accent highlight on hover)
        border_color = QColor("#4f7cff") if is_hovered else QColor("#1d212a")
        painter.setPen(QPen(border_color, 1.5 if is_hovered else 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), TILE_RADIUS, TILE_RADIUS)

    @staticmethod
    def _center_crop_source(pixmap: QPixmap, target: QRectF) -> QRectF:
        pw = float(pixmap.width())
        ph = float(pixmap.height())
        if pw <= 0 or ph <= 0 or target.height() <= 0:
            return QRectF(0, 0, pw, ph)
        target_ratio = target.width() / target.height()
        src_ratio = pw / ph
        if src_ratio > target_ratio:
            new_w = ph * target_ratio
            return QRectF((pw - new_w) * 0.5, 0.0, new_w, ph)
        new_h = pw / target_ratio
        return QRectF(0.0, (ph - new_h) * 0.5, pw, new_h)

    @staticmethod
    def _heart_rect(tile_rect: QRectF) -> QRectF:
        return QRectF(tile_rect.right() - 34, tile_rect.top() + 8, 26, 26)

    def _on_thumbnail_loaded(self, _path_key: str, _pixmap: QPixmap) -> None:
        self.viewport().update()

    def _hit_test(self, pos: QPointF) -> tuple[Screenshot | None, bool]:
        if self._hero_visible:
            hero_bottom = self.hero_banner.height() - self.verticalScrollBar().value()
            if pos.y() < hero_bottom:
                return None, False

        content_y = pos.y() + self.verticalScrollBar().value()
        content_pt = QPointF(pos.x(), content_y)
        idx = bisect_left(self._row_bottoms, int(content_y))
        if idx >= len(self._rows):
            return None, False
        row = self._rows[idx]
        if not isinstance(row, _TileRow) or content_y < row.y_top:
            return None, False

        for item in row.items:
            if item.rect.contains(content_pt):
                on_heart = self._heart_rect(item.rect).adjusted(-4, -4, 4, 4).contains(content_pt)
                return item.shot, on_heart
        return None, False

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        shot, on_heart = self._hit_test(event.position())
        new_key = shot.path_key if shot else None
        if new_key != self._hovered_key or on_heart != self._hovered_heart:
            self._hovered_key = new_key
            self._hovered_heart = on_heart
            self.viewport().setCursor(
                Qt.CursorShape.PointingHandCursor if shot else Qt.CursorShape.ArrowCursor
            )
            self.viewport().update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        if self._hovered_key is not None:
            self._hovered_key = None
            self._hovered_heart = False
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            self.viewport().update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            shot, on_heart = self._hit_test(event.position())
            if shot is not None:
                if on_heart:
                    self.favorite_toggled.emit(shot)
                    self.viewport().update()
                else:
                    self.photo_clicked.emit(shot)
                return
        super().mousePressEvent(event)

    @staticmethod
    def _count_label(n: int) -> str:
        return f"{n:,} photo{'s' if n != 1 else ''}"
