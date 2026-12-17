from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from keyboard_go.domain.board import Player, Point
from keyboard_go.domain.game_state import GameState, GameStatus


@dataclass(frozen=True, slots=True)
class BoardTheme:
    name: str = "classic"
    window_bg: str = "#2B2B2B"
    board_bg: str = "#D8A85C"
    grid: str = "#3E2A12"
    black_stone: str = "#141414"
    white_stone: str = "#FAF8F0"
    white_border: str = "#777777"
    cursor: str = "#1E88E5"
    illegal: str = "#D32F2F"
    last_move: str = "#C62828"
    text: str = "#FFFFFF"

    @classmethod
    def classic(cls) -> BoardTheme:
        return cls()

    @classmethod
    def high_contrast(cls) -> BoardTheme:
        return cls(
            name="high_contrast",
            window_bg="#000000",
            board_bg="#E8C36A",
            grid="#000000",
            black_stone="#000000",
            white_stone="#FFFFFF",
            white_border="#000000",
            cursor="#00A2FF",
            illegal="#FF1744",
            last_move="#FF1744",
            text="#FFFFFF",
        )


def star_points(size: int) -> list[Point]:
    if size == 19:
        values = [3, 9, 15]
        return [Point(r, c) for r in values for c in values]
    if size == 13:
        corners = [(3, 3), (3, 9), (9, 3), (9, 9)]
        return [Point(r, c) for r, c in corners] + [Point(6, 6)]
    if size == 9:
        corners = [(2, 2), (2, 6), (6, 2), (6, 6)]
        return [Point(r, c) for r, c in corners] + [Point(4, 4)]
    return []


class BoardWidget(QWidget):
    key_event = Signal(object)
    key_release_event = Signal(object)
    focus_lost = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._board_size = 9
        self._state: GameState | None = None
        self._cursor = Point(0, 0)
        self._preview_visible = False
        self._interaction_enabled = False
        self._illegal_hint: tuple[Point, str] | None = None
        self._theme = BoardTheme.classic()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(420, 420)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    @property
    def board_size(self) -> int:
        return self._board_size

    @property
    def cursor_point(self) -> Point:
        return self._cursor

    @property
    def preview_visible(self) -> bool:
        return self._preview_visible

    @property
    def interaction_enabled(self) -> bool:
        return self._interaction_enabled

    @property
    def illegal_hint(self) -> tuple[Point, str] | None:
        return self._illegal_hint

    @property
    def theme(self) -> BoardTheme:
        return self._theme

    def set_theme(self, theme: BoardTheme) -> None:
        self._theme = theme
        self.update()

    def set_game_state(self, state: GameState) -> None:
        self._state = state
        self._board_size = state.board.size
        self._cursor = self._clamp(self._cursor)
        self.update()

    def clear_game_state(self) -> None:
        self._state = None
        self._preview_visible = False
        self._illegal_hint = None
        self.update()

    def _clamp(self, point: Point) -> Point:
        return Point(
            max(0, min(self._board_size - 1, point.row)),
            max(0, min(self._board_size - 1, point.col)),
        )

    def set_cursor_point(self, point: Point) -> None:
        clamped = self._clamp(point)
        if clamped != self._cursor:
            self._cursor = clamped
            if self._illegal_hint is not None and self._illegal_hint[0] != clamped:
                self._illegal_hint = None
            self.update()

    def set_preview_visible(self, visible: bool) -> None:
        if visible != self._preview_visible:
            self._preview_visible = visible
            self.update()

    def set_interaction_enabled(self, enabled: bool) -> None:
        if enabled != self._interaction_enabled:
            self._interaction_enabled = enabled
            if not enabled:
                self._preview_visible = False
            self.update()

    def set_illegal_hint(self, point: Point, reason: str) -> None:
        self._illegal_hint = (point, reason)
        self.update()

    def clear_illegal_hint(self) -> None:
        if self._illegal_hint is not None:
            self._illegal_hint = None
            self.update()

    def _metrics(self) -> tuple[float, float, float]:
        w = max(1, self.width())
        h = max(1, self.height())
        n = self._board_size
        cell = min(w, h) / (n + 1.0)
        ox = (w - cell * (n - 1)) / 2.0
        oy = (h - cell * (n - 1)) / 2.0
        return ox, oy, cell

    def point_to_pixel(self, point: Point) -> QPointF:
        ox, oy, cell = self._metrics()
        return QPointF(ox + point.col * cell, oy + point.row * cell)

    def paintEvent(self, event: QPaintEvent) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        theme = self._theme
        painter.fillRect(self.rect(), QColor(theme.window_bg))
        ox, oy, cell = self._metrics()
        n = self._board_size
        board_left = ox - cell * 0.65
        board_top = oy - cell * 0.65
        board_side = cell * (n - 1) + cell * 1.3
        painter.fillRect(
            QRectF(board_left, board_top, board_side, board_side),
            QColor(theme.board_bg),
        )

        grid_pen = QPen(QColor(theme.grid))
        grid_pen.setWidthF(max(1.0, cell * 0.025))
        painter.setPen(grid_pen)
        for i in range(n):
            x0 = ox + i * cell
            y0 = oy + i * cell
            painter.drawLine(QPointF(x0, oy), QPointF(x0, oy + (n - 1) * cell))
            painter.drawLine(QPointF(ox, y0), QPointF(ox + (n - 1) * cell, y0))

        painter.setBrush(QColor(theme.grid))
        painter.setPen(Qt.PenStyle.NoPen)
        star_radius = max(2.0, cell * 0.09)
        for star in star_points(n):
            center = self.point_to_pixel(star)
            painter.drawEllipse(center, star_radius, star_radius)

        state = self._state
        if state is not None:
            stone_radius = cell * 0.43
            for row in range(n):
                for col in range(n):
                    cell_value = state.board.get(Point(row, col))
                    if cell_value is None:
                        continue
                    center = self.point_to_pixel(Point(row, col))
                    self._draw_stone(painter, center, stone_radius, cell_value, state.current_player)
            if state.last_move is not None and state.last_move.point is not None:
                last_point = state.last_move.point
                if last_point.is_on_board(n):
                    center = self.point_to_pixel(last_point)
                    marker_radius = max(2.5, cell * 0.12)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor(theme.last_move))
                    painter.drawEllipse(center, marker_radius, marker_radius)

            if (
                self._preview_visible
                and self._interaction_enabled
                and state.status is GameStatus.ACTIVE
                and state.board.get(self._cursor) is None
            ):
                center = self.point_to_pixel(self._cursor)
                preview_color = QColor(
                    theme.black_stone
                    if state.current_player is Player.BLACK
                    else theme.white_stone
                )
                preview_color.setAlpha(115)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(preview_color)
                painter.drawEllipse(center, stone_radius, stone_radius)

        if state is not None:
            center = self.point_to_pixel(self._cursor)
            half = cell * 0.48
            cursor_pen = QPen(QColor(theme.cursor))
            cursor_pen.setWidthF(max(2.0, cell * 0.07))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(cursor_pen)
            painter.drawRoundedRect(
                QRectF(
                    center.x() - half,
                    center.y() - half,
                    half * 2,
                    half * 2,
                ),
                cell * 0.09,
                cell * 0.09,
            )

        if self._illegal_hint is not None:
            hint_point, _ = self._illegal_hint
            center = self.point_to_pixel(hint_point)
            r = cell * 0.36
            pen = QPen(QColor(theme.illegal))
            pen.setWidthF(max(2.5, cell * 0.075))
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(center, r, r)
            painter.drawLine(
                QPointF(center.x() - r * 0.7, center.y() - r * 0.7),
                QPointF(center.x() + r * 0.7, center.y() + r * 0.7),
            )
            painter.drawLine(
                QPointF(center.x() - r * 0.7, center.y() + r * 0.7),
                QPointF(center.x() + r * 0.7, center.y() - r * 0.7),
            )
        painter.end()

    def _draw_stone(
        self,
        painter: QPainter,
        center: QPointF,
        radius: float,
        color: Player,
        next_player: Player,
    ) -> None:
        del next_player
        theme = self._theme
        if color is Player.BLACK:
            painter.setBrush(QColor(theme.black_stone))
            painter.setPen(QPen(QColor("#000000"), 1.0))
        else:
            painter.setBrush(QColor(theme.white_stone))
            painter.setPen(QPen(QColor(theme.white_border), 1.0))
        painter.drawEllipse(center, radius, radius)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        self.key_event.emit(event)
        event.accept()

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        self.key_release_event.emit(event)
        event.accept()

    def focusOutEvent(self, event: object) -> None:
        self.focus_lost.emit()
        super().focusOutEvent(event)  # type: ignore[arg-type]
