from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from tests.conftest import (
    FakeEngine,
    ImmediateDispatcher,
    RecordingListener,
    make_controller,
    white_point,
)

from keyboard_go.application.game_controller import GameController
from keyboard_go.application.game_session import GameConfig, GamePhase
from keyboard_go.domain.board import Player, Point
from keyboard_go.domain.game_state import Move
from keyboard_go.infrastructure.persistence import GameRepositoryImpl

T = TypeVar("T")


def test_new_game_and_legal_human_move_invokes_engine() -> None:
    engine = FakeEngine([white_point(0, 0)])
    controller, _, listener, session = make_controller(
        config=GameConfig(board_size=9, difficulty="hard"), engine=engine, start=False
    )
    assert controller.phase is GamePhase.IDLE
    controller.new_game(session.config)
    assert controller.phase is GamePhase.HUMAN_TURN
    assert listener.states and listener.phases[-1] is GamePhase.HUMAN_TURN
    assert listener.messages[-1] == ("新对局开始，黑方先手", "info")
    assert controller.submit_human_move(Point(4, 4)) is True
    assert controller.phase is GamePhase.HUMAN_TURN
    assert engine.started == 1
    assert engine.synced[0][0] == (
        Move(Player.BLACK, Point(4, 4)),
    )
    assert engine.difficulties[0].name == "hard"
    assert session.state.board.get(Point(4, 4)) is Player.BLACK
    assert session.state.board.get(Point(0, 0)) is Player.WHITE
    assert [p for p in listener.phases if p is GamePhase.VALIDATING] == [
        GamePhase.VALIDATING
    ]


def test_illegal_move_keeps_turn_and_reports_chinese_message() -> None:
    controller, engine, listener, session = make_controller([white_point(0, 0)])
    controller.submit_human_move(Point(4, 4))  # black at (4,4), white at (0,0)
    assert controller.phase is GamePhase.HUMAN_TURN
    before = session.state
    ok = controller.submit_human_move(Point(4, 4))
    assert ok is False
    assert controller.phase is GamePhase.HUMAN_TURN
    assert session.state == before
    assert listener.messages[-1] == ("该位置已有棋子", "warn")
    assert engine.started == 1


def test_ai_failure_rolls_back_human_move() -> None:
    engine = FakeEngine()
    engine.fail_on_genmove = RuntimeError("engine crashed")
    controller, _, listener, session = make_controller([], engine=engine)
    ok = controller.submit_human_move(Point(4, 4))
    assert ok is True
    assert controller.phase is GamePhase.HUMAN_TURN
    assert session.state.board.get(Point(4, 4)) is None
    assert len(session.records) == 0
    assert "AI 思考失败" in listener.messages[-1][0]
    assert listener.messages[-1][1] == "error"


def test_undo_pair_pass_and_resign_flow() -> None:
    controller, _, listener, session = make_controller(
        [white_point(1, 1), white_point(2, 2)]
    )
    controller.submit_human_move(Point(4, 4))
    assert session.can_undo()
    assert controller.undo() is True
    assert session.state.board.get(Point(4, 4)) is None
    assert session.state.board.get(Point(1, 1)) is None
    assert controller.phase is GamePhase.HUMAN_TURN
    assert controller.undo() is False
    assert listener.messages[-1] == ("现在不能悔棋", "warn")

    # Two passes: human pass then AI pass -> final score.
    engine = FakeEngine()
    controller2, engine2, listener2, session2 = make_controller([], engine=engine)
    controller2.submit_human_pass()
    # FakeEngine 默认返回 pass，双方连续 Pass 直接进入终局计分
    assert session2.phase is GamePhase.GAME_OVER
    assert session2.state.result is not None
    assert session2.state.result.winner is Player.BLACK
    assert session2.state.result.reason == "engine_final_score"
    assert listener2.game_over[-1][0] is None or listener2.game_over[-1][0].winner is Player.BLACK

    controller3, _, listener3, session3 = make_controller([white_point(0, 0)])
    controller3.submit_human_resign()
    assert controller3.phase is GamePhase.GAME_OVER
    assert session3.state.result is not None
    assert session3.state.result.winner is Player.WHITE
    assert listener3.game_over[-1][0].reason == "resign"


def test_final_score_failure_and_retry() -> None:
    engine = FakeEngine()
    engine.score_result = None
    controller, _, listener, session = make_controller([], engine=engine)
    controller.submit_human_pass()
    # FakeEngine default genmove is a pass => game over, final_score raises because score_result is None.
    assert controller.phase is GamePhase.GAME_OVER
    assert session.state.result is None
    assert controller.score_failed is True
    assert listener.messages[-1][1] == "error"
    assert listener.game_over[-1] == (None, False)

    from keyboard_go.application.game_controller import EngineFinalScore

    engine.score_result = EngineFinalScore(winner=Player.WHITE, margin=1.0)
    assert controller.retry_final_score() is True
    assert session.state.result is not None
    assert session.state.result.winner is Player.WHITE
    assert controller.score_failed is False


def test_save_open_guards_and_roundtrip(tmp_path: Path) -> None:
    controller, _, listener, session = make_controller([white_point(0, 0)])
    controller.submit_human_move(Point(4, 4))
    path = tmp_path / "game.kgsave.json"
    assert controller.save_game(path) is True
    assert path.exists()
    assert "已保存" in listener.messages[-1][0]

    controller.new_game(session.config)
    assert session.state.move_number == 0
    assert controller.open_game(path) is True
    assert session.state.board.get(Point(4, 4)) is Player.BLACK
    assert session.state.board.get(Point(0, 0)) is Player.WHITE

    missing = tmp_path / "missing.json"
    assert controller.open_game(missing) is False
    assert "打开失败" in listener.messages[-1][0]

    # Save during AI thinking is rejected.
    class DeferredRunner:
        def __init__(self) -> None:
            self.calls: list[
                tuple[
                    Callable[[], object],
                    Callable[[object], None],
                    Callable[[BaseException], None],
                ]
            ] = []

        def submit(
            self,
            task: Callable[[], T],
            on_success: Callable[[T], None],
            on_error: Callable[[BaseException], None],
        ) -> None:
            self.calls.append((task, on_success, on_error))  # type: ignore[arg-type]

    runner = DeferredRunner()
    session2 = controller.session
    listener2 = RecordingListener()
    engine2 = FakeEngine([white_point(0, 0)])
    c2 = GameController(
        session=session2,
        engine=engine2,
        task_runner=runner,
        dispatcher=ImmediateDispatcher(),
        repository=GameRepositoryImpl(),
        listener=listener2,
    )
    c2.new_game(GameConfig(board_size=9))
    c2.submit_human_move(Point(2, 2))
    assert c2.phase is GamePhase.AI_THINKING
    assert c2.save_game(tmp_path / "thinking.json") is False
    assert "AI 思考中" in listener2.messages[-1][0]
    assert c2.open_game(path) is False


def test_stale_ai_result_is_discarded_after_new_game() -> None:
    class DeferredRunner:
        def __init__(self) -> None:
            self.calls: list[
                tuple[
                    Callable[[], object],
                    Callable[[object], None],
                    Callable[[BaseException], None],
                ]
            ] = []

        def submit(
            self,
            task: Callable[[], T],
            on_success: Callable[[T], None],
            on_error: Callable[[BaseException], None],
        ) -> None:
            self.calls.append((task, on_success, on_error))  # type: ignore[arg-type]

    runner = DeferredRunner()
    engine = FakeEngine([white_point(0, 0)])
    listener = RecordingListener()
    from keyboard_go.application.game_session import GameSession

    session = GameSession(GameConfig(board_size=9))
    controller = GameController(
        session=session,
        engine=engine,
        task_runner=runner,
        dispatcher=ImmediateDispatcher(),
        repository=GameRepositoryImpl(),
        listener=listener,
    )
    controller.new_game(session.config)
    controller.submit_human_move(Point(4, 4))
    assert controller.phase is GamePhase.AI_THINKING
    assert len(runner.calls) == 1
    controller.new_game(session.config)
    task, on_success, _ = runner.calls[0]
    result = task()
    on_success(result)
    assert controller.phase is GamePhase.HUMAN_TURN
    assert session.state.board.get(Point(0, 0)) is None
