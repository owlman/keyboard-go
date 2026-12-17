from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from typing import TypeVar

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from keyboard_go.application.game_controller import (  # noqa: E402
    EngineFinalScore,
    EngineMove,
    GameController,
)
from keyboard_go.application.game_session import (  # noqa: E402
    Actor,
    Difficulty,
    GameConfig,
    GamePhase,
    GameSession,
)
from keyboard_go.domain.board import Player, Point  # noqa: E402
from keyboard_go.domain.game_state import GameResult, Move  # noqa: E402
from keyboard_go.infrastructure.persistence import (  # noqa: E402
    GameRepositoryImpl,
    PersistenceError,
)

T = TypeVar("T")


class ImmediateDispatcher:
    def post(self, fn: Callable[[], None]) -> None:
        fn()


class ImmediateTaskRunner:
    def submit(
        self,
        task: Callable[[], T],
        on_success: Callable[[T], None],
        on_error: Callable[[BaseException], None],
    ) -> None:
        try:
            result = task()
        except BaseException as exc:  # noqa: BLE001
            on_error(exc)
        else:
            on_success(result)


class FakeEngine:
    def __init__(self, moves: Sequence[Move] | None = None) -> None:
        self.moves = list(moves or [])
        self.started = 0
        self.stopped = 0
        self.synced: list[tuple[tuple[Move, ...], GameConfig]] = []
        self.difficulties: list[Difficulty] = []
        self.score_result: EngineFinalScore | None = EngineFinalScore(
            winner=Player.BLACK, margin=3.5
        )
        self.fail_on_genmove: BaseException | None = None
        self.fail_on_score: BaseException | None = None
        self.resign = False

    def start(self) -> None:
        self.started += 1

    def stop(self) -> None:
        self.stopped += 1

    def sync_position(self, history: Sequence[Move], config: GameConfig) -> None:
        self.synced.append((tuple(history), config))

    def genmove(
        self, current_player: Player, difficulty: Difficulty, config: GameConfig
    ) -> EngineMove:
        del current_player, config
        self.difficulties.append(difficulty)
        if self.fail_on_genmove is not None:
            raise self.fail_on_genmove
        if self.resign:
            return EngineMove(
                move=Move(player=Player.WHITE, point=None), resign=True
            )
        if self.moves:
            return EngineMove(move=self.moves.pop(0))
        return EngineMove(move=Move(player=Player.WHITE, point=None))

    def final_score(
        self, history: Sequence[Move], config: GameConfig
    ) -> EngineFinalScore:
        del history, config
        if self.fail_on_score is not None:
            raise self.fail_on_score
        if self.score_result is None:
            raise PersistenceError("score unavailable")
        return self.score_result


class RecordingListener:
    def __init__(self) -> None:
        self.states: list[object] = []
        self.phases: list[GamePhase] = []
        self.thinking: list[bool] = []
        self.messages: list[tuple[str, str]] = []
        self.game_over: list[tuple[GameResult | None, bool]] = []

    def on_state_changed(self, state: object) -> None:
        self.states.append(state)

    def on_phase_changed(self, phase: GamePhase) -> None:
        self.phases.append(phase)

    def on_ai_thinking_changed(self, thinking: bool) -> None:
        self.thinking.append(thinking)

    def on_status_message(self, text: str, level: str) -> None:
        self.messages.append((text, level))

    def on_game_over(self, result: GameResult | None, pending_score: bool) -> None:
        self.game_over.append((result, pending_score))


def make_controller(
    moves: Sequence[Move] | None = None,
    *,
    config: GameConfig | None = None,
    engine: FakeEngine | None = None,
    start: bool = True,
) -> tuple[GameController, FakeEngine, RecordingListener, GameSession]:
    cfg = config or GameConfig(board_size=9, komi=7.5, difficulty="normal")
    session = GameSession(cfg)
    if start:
        session.start_new_game()
    fake_engine = engine or FakeEngine(moves)
    listener = RecordingListener()
    controller = GameController(
        session=session,
        engine=fake_engine,
        task_runner=ImmediateTaskRunner(),
        dispatcher=ImmediateDispatcher(),
        repository=GameRepositoryImpl(),
        listener=listener,
    )
    return controller, fake_engine, listener, session


def white_point(row: int, col: int) -> Move:
    return Move(player=Player.WHITE, point=Point(row, col))


def black_point(row: int, col: int) -> Move:
    return Move(player=Player.BLACK, point=Point(row, col))


@pytest.fixture
def black_white_moves() -> list[Move]:
    return [white_point(0, 1), white_point(1, 0)]


@pytest.fixture
def simple_controller() -> GameController:
    controller, _, _, _ = make_controller([white_point(8, 8), white_point(8, 7)])
    return controller


__all__ = [
    "Actor",
    "FakeEngine",
    "GamePhase",
    "ImmediateDispatcher",
    "ImmediateTaskRunner",
    "RecordingListener",
    "black_point",
    "make_controller",
    "white_point",
]
