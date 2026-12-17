"""T-B18 集成测试：真实 GameController + KataGoEngine + 模拟 GTP 传输桩。

不依赖本机安装 KataGo：用 ScriptedTransport 模拟 GTP 进程响应，
验证「人类落子 → 引擎同步与 genmove → AI 落子 → 双方 Pass → final_score」
整条链路，以及引擎失败时回滚人类落子。
"""

from __future__ import annotations

from collections import defaultdict, deque
from pathlib import Path

from tests.conftest import (
    ImmediateDispatcher,
    ImmediateTaskRunner,
    RecordingListener,
)

from keyboard_go.application.config import EngineConfig
from keyboard_go.application.game_controller import GameController
from keyboard_go.application.game_session import GameConfig, GamePhase, GameSession
from keyboard_go.domain.board import Player, Point
from keyboard_go.domain.game_state import KoRule
from keyboard_go.infrastructure.gtp_client import GtpCommandError
from keyboard_go.infrastructure.kata_engine import KataGoEngine
from keyboard_go.infrastructure.persistence import GameRepositoryImpl


class ScriptedTransport:
    def __init__(
        self,
        static: dict[str, str] | None = None,
        queues: dict[str, list[str]] | None = None,
    ) -> None:
        self.static = dict(static or {})
        self.queues: dict[str, deque[str]] = defaultdict(deque)
        for command, responses in (queues or {}).items():
            self.queues[command].extend(responses)
        self.commands: list[str] = []
        self.alive = False
        self.closed = 0

    def start(self, executable: str | Path, args=(), startup_timeout_s: float = 10.0) -> None:
        del executable, args, startup_timeout_s
        self.alive = True

    def send(self, command: str, timeout_s: float = 30.0) -> str:
        del timeout_s
        self.commands.append(command)
        if self.queues[command]:
            return self.queues[command].popleft()
        if command in self.static:
            return self.static[command]
        raise GtpCommandError(command, "unexpected command in scripted transport")

    def is_alive(self) -> bool:
        return self.alive

    def close(self) -> None:
        self.closed += 1
        self.alive = False


def _engine_config(tmp_path: Path) -> EngineConfig:
    exe = tmp_path / "katago.exe"
    model = tmp_path / "model.bin.gz"
    cfg = tmp_path / "gtp.cfg"
    exe.write_bytes(b"x")
    model.write_bytes(b"x")
    cfg.write_text("x", encoding="utf-8")
    return EngineConfig(executable=exe, model_path=model, config_path=cfg)


def _controller(
    tmp_path: Path,
    transport: ScriptedTransport,
    config: GameConfig,
) -> tuple[GameController, RecordingListener, GameSession]:
    session = GameSession(config)
    listener = RecordingListener()
    controller = GameController(
        session=session,
        engine=KataGoEngine(_engine_config(tmp_path), transport=transport),
        task_runner=ImmediateTaskRunner(),
        dispatcher=ImmediateDispatcher(),
        repository=GameRepositoryImpl(),
        listener=listener,
    )
    controller.new_game(config)
    return controller, listener, session


def test_controller_with_real_katago_engine_play_and_final_score(tmp_path: Path) -> None:
    config = GameConfig(board_size=9, komi=7.5, difficulty="normal", ko_rule=KoRule.SIMPLE)
    transport = ScriptedTransport(
        static={
            "name": "KataGo",
            "boardsize 9": "",
            "clear_board": "",
            "komi 7.5": "",
            "play B E5": "",
            "play W D4": "",
            "play B pass": "",
            "play W pass": "",
            "kata-set-param maxVisits 200": "",
            "kata-set-param maxTime 1.5": "",
            "final_score": "B+7.5",
        },
        queues={"genmove W": ["D4", "pass"]},
    )
    controller, listener, session = _controller(tmp_path, transport, config)

    assert controller.phase is GamePhase.HUMAN_TURN
    assert controller.submit_human_move(Point(4, 4)) is True
    # 人类 E5 → AI D4（col 3, row 5 = Point(5, 3)）
    assert controller.phase is GamePhase.HUMAN_TURN
    assert session.state.board.get(Point(4, 4)) is Player.BLACK
    assert session.state.board.get(Point(5, 3)) is Player.WHITE
    assert "genmove W" in transport.commands
    assert "play B E5" in transport.commands

    # 人类 Pass → AI Pass → 双方连续 Pass 触发终局计分
    assert controller.submit_human_pass() is True
    assert controller.phase is GamePhase.GAME_OVER
    assert controller.score_pending is False
    assert session.state.result is not None
    assert session.state.result.winner is Player.BLACK
    assert session.state.result.margin == 7.5
    assert transport.commands.count("genmove W") == 2
    assert transport.commands[-1] == "final_score"
    # 下一次 sync_position / final_score 前的同步应重放完整历史（含 AI 落子与两次 pass）
    assert "play W D4" in transport.commands
    assert "play B pass" in transport.commands
    assert "play W pass" in transport.commands
    assert listener.game_over[-1][1] is False

    controller.shutdown()
    assert transport.closed == 1


def test_controller_rolls_back_human_move_when_engine_fails(tmp_path: Path) -> None:
    config = GameConfig(board_size=9, komi=7.5, difficulty="normal", ko_rule=KoRule.SIMPLE)
    transport = ScriptedTransport(
        static={
            "name": "KataGo",
            "boardsize 9": "",
            "clear_board": "",
            "komi 7.5": "",
            "play B E5": "",
            "kata-set-param maxVisits 200": "",
            "kata-set-param maxTime 1.5": "",
        },
        queues={"genmove W": []},
    )
    controller, listener, session = _controller(tmp_path, transport, config)

    assert controller.submit_human_move(Point(4, 4)) is True
    # genmove W 无脚本响应 → GtpCommandError → 回滚人类落子并保持黑方回合
    assert controller.phase is GamePhase.HUMAN_TURN
    assert session.state.board.get(Point(4, 4)) is None
    assert controller.is_thinking is False
    assert any("AI 思考失败" in text for text, _ in listener.messages)
