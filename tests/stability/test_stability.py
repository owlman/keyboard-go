"""T-B21 稳定性测试：连续 50 盘混合操作（新建/落子/悔棋/Pass/认输/存读档/终局）不崩溃。"""

from __future__ import annotations

from pathlib import Path

from tests.conftest import (
    FakeEngine,
    ImmediateDispatcher,
    ImmediateTaskRunner,
    RecordingListener,
)

from keyboard_go.application.game_controller import GameController
from keyboard_go.application.game_session import GameConfig, GamePhase, GameSession
from keyboard_go.domain.board import Player, Point
from keyboard_go.infrastructure.persistence import GameRepositoryImpl


def test_fifty_consecutive_games_mixed_operations(tmp_path: Path) -> None:
    sizes = (9, 13, 19)
    engine = FakeEngine()  # 默认 AI 总是 Pass
    listener = RecordingListener()
    session = GameSession(GameConfig(board_size=9))
    controller = GameController(
        session=session,
        engine=engine,
        task_runner=ImmediateTaskRunner(),
        dispatcher=ImmediateDispatcher(),
        repository=GameRepositoryImpl(),
        listener=listener,
    )
    move_point = Point(1, 1)

    for index in range(50):
        size = sizes[index % len(sizes)]
        config = GameConfig(board_size=size, komi=7.5, difficulty="normal")
        controller.new_game(config)
        assert controller.phase is GamePhase.HUMAN_TURN

        assert controller.submit_human_move(move_point) is True
        assert session.state.board.get(move_point) is Player.BLACK
        assert controller.phase is GamePhase.HUMAN_TURN  # AI 已 Pass

        mode = index % 3
        if mode == 0:
            # 悔棋应撤销「人类落子 + AI Pass」，回到空盘
            assert controller.undo() is True
            assert session.state.board.get(move_point) is None
            assert controller.submit_human_move(move_point) is True
            save_path = tmp_path / f"game_{index}.kgsave.json"
            assert controller.save_game(save_path) is True
            assert controller.open_game(save_path) is True
            assert session.state.board.get(move_point) is Player.BLACK
        elif mode == 1:
            # 认输 → 立即终局
            assert controller.submit_human_resign() is True
            assert controller.phase is GamePhase.GAME_OVER
            assert session.state.result is not None
        else:
            # 人类 Pass → 双方连续 Pass → 引擎计分终局
            assert controller.submit_human_pass() is True
            assert controller.phase is GamePhase.GAME_OVER
            assert controller.score_pending is False
            assert session.state.result is not None
            save_path = tmp_path / f"game_{index}.kgsave.json"
            assert controller.save_game(save_path) is True
            assert controller.open_game(save_path) is True
            assert session.state.result is not None

    assert len(listener.game_over) >= 1
    controller.shutdown()
