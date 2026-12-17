from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from keyboard_go.application.config import EngineConfig, resolve_engine_executable
from keyboard_go.application.game_controller import EngineFinalScore, EngineMove
from keyboard_go.application.game_session import Difficulty, GameConfig
from keyboard_go.domain.board import Player, Point
from keyboard_go.domain.game_state import Move
from keyboard_go.infrastructure.gtp_client import (
    GtpClient,
    GtpCommandError,
    GtpError,
    GtpProcessError,
)

logger = logging.getLogger(__name__)

GTP_COLUMNS = "ABCDEFGHJKLMNOPQRST"


def format_coord(point: Point, size: int) -> str:
    if not point.is_on_board(size) or size > len(GTP_COLUMNS):
        raise ValueError(f"point {point} is outside board of size {size}")
    return f"{GTP_COLUMNS[point.col]}{size - point.row}"


_COORD_RE = re.compile(r"^([A-Za-z])\s*(\d+)$")
_SCORE_RE = re.compile(r"^([BW])\+([0-9]+(?:\.[0-9]+)?)$")


def parse_coord(text: str, size: int) -> Point:
    value = text.strip()
    match = _COORD_RE.match(value)
    if not match:
        raise ValueError(f"无法解析 GTP 坐标：{text!r}")
    column_letter = match.group(1).upper()
    if column_letter not in GTP_COLUMNS:
        raise ValueError(f"无效的 GTP 列：{text!r}")
    col = GTP_COLUMNS.index(column_letter)
    row_number = int(match.group(2))
    row = size - row_number
    point = Point(row, col)
    if col >= size or not point.is_on_board(size):
        raise ValueError(f"GTP 坐标超出棋盘：{text!r}")
    return point


class GtpTransport(Protocol):
    def start(
        self,
        executable: str | Path,
        args: Sequence[str] = (),
        startup_timeout_s: float = 10.0,
    ) -> None: ...

    def send(self, command: str, timeout_s: float = 30.0) -> str: ...

    def is_alive(self) -> bool: ...

    def close(self) -> None: ...


class KataGoEngine:
    def __init__(
        self, config: EngineConfig, transport: GtpTransport | None = None
    ) -> None:
        self._config = config
        self._gtp: GtpTransport = transport if transport is not None else GtpClient()

    @property
    def config(self) -> EngineConfig:
        return self._config

    def update_config(self, config: EngineConfig) -> None:
        if config != self._config:
            self.stop()
            self._config = config

    def start(self) -> None:
        if self._gtp.is_alive():
            return
        config = self._config
        executable = resolve_engine_executable(config.executable)
        if executable is None:
            raise GtpProcessError(
                f"未找到 KataGo 可执行文件：{config.executable}，请在设置中配置"
            )
        if not config.model_path.is_file():
            raise GtpProcessError(
                f"未找到 KataGo 模型文件：{config.model_path}，请在设置中配置"
            )
        if config.config_path is not None and not config.config_path.is_file():
            raise GtpProcessError(
                f"未找到 KataGo 配置文件：{config.config_path}，请在设置中配置"
            )
        args = ["gtp", "-model", str(config.model_path)]
        if config.config_path is not None:
            args += ["-config", str(config.config_path)]
        self._gtp.start(
            executable, args, startup_timeout_s=config.startup_timeout_s
        )
        try:
            self._gtp.send("name", timeout_s=config.startup_timeout_s)
        except GtpError:
            self._gtp.close()
            raise

    def stop(self) -> None:
        self._gtp.close()

    def sync_position(self, history: Sequence[Move], config: GameConfig) -> None:
        if not self._gtp.is_alive():
            self.start()
        size = config.board_size
        self._gtp.send(f"boardsize {size}")
        self._gtp.send("clear_board")
        self._gtp.send(f"komi {config.komi:g}")
        for move in history:
            color = "B" if move.player is Player.BLACK else "W"
            coord = "pass" if move.point is None else format_coord(move.point, size)
            self._gtp.send(f"play {color} {coord}")

    def _apply_difficulty(self, difficulty: Difficulty) -> None:
        self._gtp.send(f"kata-set-param maxVisits {difficulty.max_visits}")
        self._gtp.send(f"kata-set-param maxTime {difficulty.max_time_s:g}")

    def genmove(
        self, current_player: Player, difficulty: Difficulty, config: GameConfig
    ) -> EngineMove:
        if not self._gtp.is_alive():
            self.start()
        self._apply_difficulty(difficulty)
        color = "B" if current_player is Player.BLACK else "W"
        command = f"genmove {color}"
        response = self._gtp.send(command, timeout_s=self._config.move_timeout_s)
        text = response.strip()
        lowered = text.lower()
        if lowered == "pass":
            return EngineMove(move=Move(player=current_player, point=None))
        if lowered == "resign":
            return EngineMove(
                move=Move(player=current_player, point=None), resign=True
            )
        try:
            point = parse_coord(text, config.board_size)
        except ValueError as exc:
            raise GtpCommandError(command, f"非法 genmove 响应：{text!r}") from exc
        return EngineMove(move=Move(player=current_player, point=point))

    def final_score(
        self, history: Sequence[Move], config: GameConfig
    ) -> EngineFinalScore:
        if not self._gtp.is_alive():
            self.start()
        self.sync_position(history, config)
        response = self._gtp.send(
            "final_score", timeout_s=self._config.score_timeout_s
        )
        text = response.strip()
        match = _SCORE_RE.match(text)
        if not match:
            raise GtpError(f"无法解析 final_score 响应：{text!r}")
        winner = Player.BLACK if match.group(1) == "B" else Player.WHITE
        margin = float(match.group(2))
        return EngineFinalScore(winner=winner, margin=margin, raw=text)
