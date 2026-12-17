"""T-B20 响应性测试：AI 在后台线程阻塞思考时，Qt 主线程仍能处理键盘事件与菜单。"""

from __future__ import annotations

import threading
from collections.abc import Sequence

from PySide6.QtCore import Qt

from keyboard_go.application.config import default_app_config
from keyboard_go.application.game_controller import (
    EngineFinalScore,
    EngineMove,
    GameController,
)
from keyboard_go.application.game_session import Difficulty, GameConfig, GamePhase, GameSession
from keyboard_go.domain.board import Player, Point
from keyboard_go.domain.game_state import Move
from keyboard_go.infrastructure.persistence import GameRepositoryImpl
from keyboard_go.presentation.main_window import MainWindow, QtDispatcher
from main import BackgroundTaskRunner


class BlockingEngine:
    """genmove 阻塞直到测试显式放行，模拟耗时 AI 思考。"""

    def __init__(self) -> None:
        self.genmove_started = threading.Event()
        self.release = threading.Event()
        self.stopped = 0

    def start(self) -> None:
        pass

    def stop(self) -> None:
        self.stopped += 1
        self.release.set()

    def sync_position(self, history: Sequence[Move], config: GameConfig) -> None:
        del history, config

    def genmove(
        self, current_player: Player, difficulty: Difficulty, config: GameConfig
    ) -> EngineMove:
        del current_player, difficulty, config
        self.genmove_started.set()
        assert self.release.wait(timeout=5.0), "测试未放行阻塞引擎"
        return EngineMove(move=Move(player=Player.WHITE, point=Point(8, 8)))

    def final_score(self, history: Sequence[Move], config: GameConfig) -> EngineFinalScore:
        del history, config
        return EngineFinalScore(winner=Player.BLACK, margin=3.5)


def test_gui_stays_responsive_while_ai_is_thinking(qtbot, monkeypatch) -> None:
    config = GameConfig(board_size=9, difficulty="normal")
    engine = BlockingEngine()
    runner = BackgroundTaskRunner()
    dispatcher = QtDispatcher()
    session = GameSession(config)
    controller = GameController(
        session=session,
        engine=engine,
        task_runner=runner,
        dispatcher=dispatcher,
        repository=GameRepositoryImpl(),
    )
    controller.new_game(config)
    win = MainWindow(controller, app_config=default_app_config())
    monkeypatch.setattr(win, "_show_confirm_dialog", lambda *args, **kwargs: True)
    monkeypatch.setattr(win, "_show_game_over_dialog", lambda result, failed: False)
    qtbot.addWidget(win)
    win.show()
    win.board.setFocus()
    qtbot.wait(10)

    try:
        # 键盘落子后 AI 立即进入后台线程的 genmove 并阻塞
        qtbot.keyClick(win.board, Qt.Key.Key_Right)
        qtbot.keyClick(win.board, Qt.Key.Key_Return)
        assert engine.genmove_started.wait(timeout=2.0)
        qtbot.wait(20)
        assert controller.phase is GamePhase.AI_THINKING
        assert controller.is_thinking is True

        # 主线程没有被阻塞：空格仍能打开菜单、Esc 关闭
        qtbot.keyClick(win.board, Qt.Key.Key_Space)
        qtbot.wait(10)
        assert win.menu_overlay.isVisible()
        qtbot.keyClick(win.menu_overlay.buttons[0], Qt.Key.Key_Escape)
        qtbot.wait(10)
        assert not win.menu_overlay.isVisible()

        # 放行 AI，结果通过 QtDispatcher 回到主线程并正常落子
        engine.release.set()
        qtbot.waitUntil(lambda: not controller.is_thinking, timeout=3000)
        assert controller.phase is GamePhase.HUMAN_TURN
        assert session.state.board.get(Point(8, 8)) is Player.WHITE
        assert session.state.board.get(Point(0, 1)) is Player.BLACK
    finally:
        engine.release.set()
        controller.shutdown()
        runner.shutdown()
