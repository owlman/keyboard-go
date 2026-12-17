from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, TypeVar

from keyboard_go.application.game_session import (
    Difficulty,
    GameConfig,
    GamePhase,
    GameSession,
    GameSnapshot,
    get_difficulty,
)
from keyboard_go.domain.board import Player, Point
from keyboard_go.domain.game_state import GameResult, Move
from keyboard_go.domain.rules import IllegalMoveReason
from keyboard_go.domain.scoring import AreaScorer

logger = logging.getLogger(__name__)

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class EngineMove:
    move: Move
    resign: bool = False


@dataclass(frozen=True, slots=True)
class EngineFinalScore:
    winner: Player
    margin: float
    raw: str = ""


class AiEngine(Protocol):
    def start(self) -> None: ...

    def stop(self) -> None: ...

    def sync_position(self, history: Sequence[Move], config: GameConfig) -> None: ...

    def genmove(
        self, current_player: Player, difficulty: Difficulty, config: GameConfig
    ) -> EngineMove: ...

    def final_score(
        self, history: Sequence[Move], config: GameConfig
    ) -> EngineFinalScore: ...


class TaskRunner(Protocol):
    def submit(
        self,
        task: Callable[[], T],
        on_success: Callable[[T], None],
        on_error: Callable[[BaseException], None],
    ) -> None: ...


class Dispatcher(Protocol):
    def post(self, fn: Callable[[], None]) -> None: ...


class GameRepository(Protocol):
    def save(self, path: Path, snapshot: GameSnapshot) -> None: ...

    def load(self, path: Path) -> GameSnapshot: ...

    def export_sgf(self, path: Path, snapshot: GameSnapshot) -> None: ...

    def import_sgf(self, path: Path, config: GameConfig) -> GameSnapshot: ...


class GameListener(Protocol):
    def on_state_changed(self, state: object) -> None: ...

    def on_phase_changed(self, phase: GamePhase) -> None: ...

    def on_ai_thinking_changed(self, thinking: bool) -> None: ...

    def on_status_message(self, text: str, level: str) -> None: ...

    def on_game_over(self, result: GameResult | None, pending_score: bool) -> None: ...


class NullListener:
    def on_state_changed(self, state: object) -> None:
        pass

    def on_phase_changed(self, phase: GamePhase) -> None:
        pass

    def on_ai_thinking_changed(self, thinking: bool) -> None:
        pass

    def on_status_message(self, text: str, level: str) -> None:
        pass

    def on_game_over(self, result: GameResult | None, pending_score: bool) -> None:
        pass


_REASONS_ZH: dict[IllegalMoveReason, str] = {
    IllegalMoveReason.OUT_OF_BOUNDS: "落子超出棋盘范围",
    IllegalMoveReason.OCCUPIED: "该位置已有棋子",
    IllegalMoveReason.SUICIDE: "禁止自杀落子",
    IllegalMoveReason.KO: "劫争：不能立即回提",
    IllegalMoveReason.SUPERKO: "超级劫：不能重复历史局面",
    IllegalMoveReason.GAME_OVER: "对局已经结束",
    IllegalMoveReason.WRONG_TURN: "还没有轮到你落子",
}


class GameController:
    def __init__(
        self,
        session: GameSession,
        engine: AiEngine,
        task_runner: TaskRunner,
        dispatcher: Dispatcher,
        repository: GameRepository,
        listener: GameListener | None = None,
    ) -> None:
        self._session = session
        self._engine = engine
        self._task_runner = task_runner
        self._dispatcher = dispatcher
        self._repository = repository
        self._listener: GameListener | None = listener
        self._generation = 0
        self._thinking = False
        self._pending_human = False
        self._score_pending = False
        self._score_failed = False
        self._dead_stones: frozenset[Point] = frozenset()
        self._last_message = ""

    @property
    def session(self) -> GameSession:
        return self._session

    @property
    def phase(self) -> GamePhase:
        return self._session.phase

    @property
    def last_message(self) -> str:
        return self._last_message

    @property
    def is_thinking(self) -> bool:
        return self._thinking

    @property
    def score_pending(self) -> bool:
        return self._score_pending

    @property
    def score_failed(self) -> bool:
        return self._score_failed

    @property
    def dead_stones(self) -> frozenset[Point]:
        return self._dead_stones

    def set_listener(self, listener: GameListener | None) -> None:
        self._listener = listener

    # ----- listener helpers -----

    def _emit_state(self) -> None:
        if self._listener is not None and self._session.has_state:
            self._listener.on_state_changed(self._session.state)

    def _emit_phase(self) -> None:
        if self._listener is not None:
            self._listener.on_phase_changed(self._session.phase)

    def _emit_thinking(self, thinking: bool) -> None:
        if self._listener is not None:
            self._listener.on_ai_thinking_changed(thinking)

    def _emit_status(self, text: str, level: str = "info") -> None:
        self._last_message = text
        if self._listener is not None:
            self._listener.on_status_message(text, level)

    def _emit_game_over(self, result: GameResult | None, pending_score: bool) -> None:
        if self._listener is not None:
            self._listener.on_game_over(result, pending_score)

    # ----- game lifecycle -----

    def new_game(self, config: GameConfig) -> bool:
        if self._session.phase is GamePhase.AI_THINKING:
            self._emit_status("AI 思考中，暂不能开始新对局", "warn")
            return False
        self._generation += 1
        was_thinking = self._thinking
        self._thinking = False
        self._pending_human = False
        self._score_pending = False
        self._score_failed = False
        self._dead_stones = frozenset()
        if was_thinking:
            self._emit_thinking(False)
        self._session.new_game(config)
        self._emit_state()
        self._emit_phase()
        self._emit_status("新对局开始，黑方先手", "info")
        return True

    def save_game(self, path: Path) -> bool:
        phase = self._session.phase
        if phase not in (GamePhase.HUMAN_TURN, GamePhase.GAME_OVER):
            self._emit_status("AI 思考中，暂不能保存", "warn")
            return False
        try:
            snapshot = self._session.to_snapshot(dead_stones=self._dead_stones)
            self._repository.save(path, snapshot)
        except Exception as exc:  # noqa: BLE001
            logger.exception("保存对局失败")
            self._emit_status(f"保存失败：{exc}", "error")
            return False
        self._emit_status(f"对局已保存到 {path}", "info")
        return True

    def open_game(self, path: Path) -> bool:
        if self._session.phase is GamePhase.AI_THINKING:
            self._emit_status("AI 思考中，暂不能打开存档", "warn")
            return False
        try:
            snapshot = self._repository.load(path)
            GameSession.from_snapshot(snapshot)
        except Exception as exc:  # noqa: BLE001
            logger.exception("打开存档失败")
            self._emit_status(f"打开失败：{exc}", "error")
            return False
        self._generation += 1
        self._thinking = False
        self._pending_human = False
        self._score_pending = False
        self._score_failed = False
        self._dead_stones = snapshot.dead_stones
        self._session.restore(snapshot)
        self._emit_state()
        self._emit_phase()
        self._emit_status(f"已打开存档 {path}", "info")
        state = self._session.state
        if self._session.phase is GamePhase.GAME_OVER:
            if state.result is None:
                self._finalize_local_score()
            else:
                self._emit_game_over(state.result, False)
        return True

    def save_sgf(self, path: Path) -> bool:
        phase = self._session.phase
        if phase not in (GamePhase.HUMAN_TURN, GamePhase.GAME_OVER):
            self._emit_status("AI 思考中，暂不能导出 SGF", "warn")
            return False
        try:
            snapshot = self._session.to_snapshot(dead_stones=self._dead_stones)
            self._repository.export_sgf(path, snapshot)
        except Exception as exc:  # noqa: BLE001
            logger.exception("导出 SGF 失败")
            self._emit_status(f"SGF 导出失败：{exc}", "error")
            return False
        self._emit_status(f"SGF 已导出到 {path}", "info")
        return True

    def open_sgf(self, path: Path) -> bool:
        if self._session.phase is GamePhase.AI_THINKING:
            self._emit_status("AI 思考中，暂不能导入 SGF", "warn")
            return False
        try:
            snapshot = self._repository.import_sgf(path, self._session.config)
            GameSession.from_snapshot(snapshot)
        except Exception as exc:  # noqa: BLE001
            logger.exception("导入 SGF 失败")
            self._emit_status(f"SGF 导入失败：{exc}", "error")
            return False
        self._generation += 1
        self._thinking = False
        self._pending_human = False
        self._score_pending = False
        self._score_failed = False
        self._dead_stones = frozenset()
        self._session.restore(snapshot)
        self._emit_state()
        self._emit_phase()
        self._emit_status(f"已导入 SGF 对局 {path}", "info")
        if self._session.phase is GamePhase.GAME_OVER:
            state = self._session.state
            if state.result is None:
                self._finalize_local_score()
            else:
                self._emit_game_over(state.result, False)
        return True

    def submit_human_move(self, point: Point) -> bool:
        if self._session.phase is not GamePhase.HUMAN_TURN:
            if self._session.phase is GamePhase.AI_THINKING:
                self._emit_status("AI 思考中，请稍候", "warn")
            else:
                self._emit_status("当前不能落子", "warn")
            return False
        if self._listener is not None:
            self._listener.on_phase_changed(GamePhase.VALIDATING)
        legality = self._session.check_human_move(point)
        if not legality.legal:
            reason = legality.reason or IllegalMoveReason.OUT_OF_BOUNDS
            if self._listener is not None:
                self._listener.on_phase_changed(self._session.phase)
            self._emit_status(_REASONS_ZH.get(reason, "非法落子"), "warn")
            return False
        try:
            self._session.apply_human_move(point)
        except Exception as exc:  # noqa: BLE001
            logger.exception("应用人类落子失败")
            if self._listener is not None:
                self._listener.on_phase_changed(self._session.phase)
            self._emit_status(f"落子失败：{exc}", "error")
            return False
        self._pending_human = True
        self._emit_state()
        self._emit_phase()
        self._request_ai_move()
        return True

    def submit_human_pass(self) -> bool:
        if self._session.phase is not GamePhase.HUMAN_TURN:
            self._emit_status("当前不能 Pass", "warn")
            return False
        try:
            self._session.apply_human_pass()
        except Exception as exc:  # noqa: BLE001
            logger.exception("人类 Pass 失败")
            self._emit_status(f"Pass 失败：{exc}", "error")
            return False
        self._emit_state()
        self._emit_phase()
        if self._session.phase is GamePhase.GAME_OVER:
            self._emit_status("双方连续 Pass，正在本地计分…", "info")
            self._finalize_local_score()
        else:
            self._pending_human = True
            self._request_ai_move()
        return True

    def submit_human_resign(self) -> bool:
        if self._session.phase is not GamePhase.HUMAN_TURN:
            self._emit_status("当前不能认输", "warn")
            return False
        try:
            self._session.apply_human_resign()
        except Exception as exc:  # noqa: BLE001
            logger.exception("人类认输失败")
            self._emit_status(f"认输失败：{exc}", "error")
            return False
        self._emit_state()
        self._emit_phase()
        self._emit_status("黑方认输，白方中盘胜", "info")
        self._emit_game_over(self._session.state.result, False)
        return True

    def undo(self) -> bool:
        if self._session.phase is not GamePhase.HUMAN_TURN or not self._session.can_undo():
            self._emit_status("现在不能悔棋", "warn")
            return False
        self._generation += 1
        self._session.undo()
        self._emit_state()
        self._emit_status("已悔棋，恢复到你上一次落子之前", "info")
        return True

    def retry_final_score(self) -> bool:
        if (
            self._session.phase is not GamePhase.GAME_OVER
            or self._session.state.result is not None
            or self._score_pending
        ):
            return False
        self._emit_status("重新进行本地计分…", "info")
        return self._finalize_local_score()

    def rescore_with_dead_stones(self, dead_stones: frozenset[Point]) -> bool:
        """Recompute local area score after the user adjusts dead stones."""
        if self._session.phase is not GamePhase.GAME_OVER:
            self._emit_status("只有终局后才能调整死子", "warn")
            return False
        state = self._session.state
        if not state.is_finished:
            self._emit_status("对局尚未结束", "warn")
            return False
        if state.result is not None and state.result.reason == "resign":
            self._emit_status("认负对局不需要重新计分", "warn")
            return False
        try:
            summary = AreaScorer.score(state, dead_stones)
            self._session.replace_score(summary)
        except Exception as exc:  # noqa: BLE001
            logger.exception("按死子重新计分失败")
            self._emit_status(f"重新计分失败：{exc}", "error")
            return False
        self._dead_stones = dead_stones
        self._score_pending = False
        self._score_failed = False
        self._emit_state()
        self._emit_game_over(self._session.state.result, False)
        self._emit_status("已按所选死子重新计算终局结果", "info")
        return True

    # ----- background tasks -----

    def _request_ai_move(self) -> None:
        self._generation += 1
        generation = self._generation
        session = self._session
        config = session.config
        history = session.current_move_list()
        current_player = session.state.current_player
        difficulty = get_difficulty(config.difficulty)

        def task() -> EngineMove:
            self._engine.start()
            self._engine.sync_position(history, config)
            return self._engine.genmove(current_player, difficulty, config)

        self._thinking = True
        self._emit_thinking(True)

        def on_success(result: EngineMove) -> None:
            self._dispatcher.post(lambda: self._on_ai_success(generation, result))

        def on_error(exc: BaseException) -> None:
            self._dispatcher.post(lambda: self._on_ai_error(generation, exc))

        try:
            self._task_runner.submit(task, on_success, on_error)
        except Exception as exc:  # noqa: BLE001
            on_error(exc)

    def _on_ai_success(self, generation: int, engine_move: EngineMove) -> None:
        if generation != self._generation or self._session.phase is not GamePhase.AI_THINKING:
            return
        self._thinking = False
        self._emit_thinking(False)
        try:
            if engine_move.resign:
                self._session.apply_ai_resign()
            else:
                self._session.apply_ai_move(engine_move.move)
        except Exception as exc:  # noqa: BLE001
            logger.exception("处理 AI 应答失败")
            self._handle_ai_failure(exc)
            return
        self._emit_state()
        self._emit_phase()
        if self._session.phase is GamePhase.GAME_OVER:
            self._pending_human = False
            self._emit_status("双方连续 Pass，正在本地计分…", "info")
            self._finalize_local_score()
        else:
            self._pending_human = False

    def _on_ai_error(self, generation: int, exc: BaseException) -> None:
        if generation != self._generation or self._session.phase is not GamePhase.AI_THINKING:
            return
        logger.error("AI 思考失败：%s", exc)
        self._thinking = False
        self._emit_thinking(False)
        self._handle_ai_failure(exc)

    def _handle_ai_failure(self, exc: BaseException) -> None:
        if self._session.phase is GamePhase.AI_THINKING:
            try:
                self._session.rollback_pending_human_move()
                self._pending_human = False
            except Exception:  # noqa: BLE001
                logger.exception("回滚人类落子失败")
        self._emit_state()
        self._emit_phase()
        self._emit_status(f"AI 思考失败（{exc}），已撤回刚才的落子，请重试", "error")

    def _finalize_local_score(self) -> bool:
        if self._session.phase is not GamePhase.GAME_OVER:
            return False
        state = self._session.state
        if not state.is_finished:
            return False
        try:
            dead = AreaScorer.suggest_dead_stones(state)
            summary = AreaScorer.score(state, dead)
            if state.result is None:
                self._session.finish_with_score(summary)
            elif state.result.reason != "resign":
                self._session.replace_score(summary)
        except Exception as exc:  # noqa: BLE001
            logger.exception("本地终局计分失败")
            self._score_pending = False
            self._score_failed = True
            self._emit_status(f"终局结果计算失败（{exc}），可按“重试计分”重新尝试", "error")
            self._emit_game_over(None, False)
            return False
        self._dead_stones = dead
        self._score_pending = False
        self._score_failed = False
        self._emit_state()
        self._emit_game_over(self._session.state.result, False)
        return True

    def shutdown(self) -> None:
        self._generation += 1
        if self._thinking:
            self._thinking = False
            self._emit_thinking(False)
        try:
            self._engine.stop()
        except Exception:  # noqa: BLE001
            logger.exception("关闭引擎失败")
