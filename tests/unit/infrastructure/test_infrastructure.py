from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from keyboard_go.application.config import missing_engine_files, resolve_engine_executable
from keyboard_go.application.game_controller import EngineFinalScore
from keyboard_go.application.game_session import Difficulty, GameConfig, GameSession
from keyboard_go.domain.board import Player, Point
from keyboard_go.domain.game_state import KoRule, Move
from keyboard_go.infrastructure.gtp_client import (
    GtpClient,
    GtpCommandError,
    GtpError,
    GtpProcessError,
    GtpTimeoutError,
)
from keyboard_go.infrastructure.kata_engine import (
    EngineConfig,
    KataGoEngine,
    format_coord,
    parse_coord,
)
from keyboard_go.infrastructure.logging_setup import setup_logging
from keyboard_go.infrastructure.persistence import (
    AppConfig,
    ConfigStore,
    GameRepositoryImpl,
    PersistenceError,
    default_app_config,
    snapshot_from_dict,
    snapshot_to_dict,
)


class FakeTransport:
    def __init__(self, responses: dict[str, str], alive: bool = False) -> None:
        self.responses = responses
        self.alive = alive
        self.started: list[tuple[str, tuple[str, ...], float]] = []
        self.commands: list[tuple[str, float]] = []
        self.closed = 0
        self.delay_commands: set[str] = set()

    def start(self, executable: str | Path, args=(), startup_timeout_s: float = 10.0) -> None:
        self.started.append((str(executable), tuple(args), startup_timeout_s))
        self.alive = True

    def send(self, command: str, timeout_s: float = 30.0) -> str:
        self.commands.append((command, timeout_s))
        if command not in self.responses:
            raise GtpCommandError(command, "unknown command")
        return self.responses[command]

    def is_alive(self) -> bool:
        return self.alive

    def close(self) -> None:
        self.closed += 1
        self.alive = False


def make_engine_config(tmp_path: Path) -> EngineConfig:
    exe = tmp_path / "katago.exe"
    model = tmp_path / "model.bin.gz"
    cfg = tmp_path / "gtp.cfg"
    exe.write_bytes(b"x")
    model.write_bytes(b"x")
    cfg.write_text("x", encoding="utf-8")
    return EngineConfig(executable=exe, model_path=model, config_path=cfg)


def test_gtp_coordinates() -> None:
    assert format_coord(Point(0, 0), 9) == "A9"
    assert format_coord(Point(8, 8), 9) == "J1"
    assert parse_coord("A9", 9) == Point(0, 0)
    assert parse_coord("j1", 9) == Point(8, 8)
    with pytest.raises(ValueError):
        format_coord(Point(9, 0), 9)
    with pytest.raises(ValueError):
        parse_coord("I5", 9)
    with pytest.raises(ValueError):
        parse_coord("A10", 9)
    with pytest.raises(ValueError):
        parse_coord("bad", 9)


def test_gtp_client_against_mock_process(tmp_path: Path) -> None:
    script = tmp_path / "mock_gtp.py"
    script.write_text(
        "\n".join(
            [
                "import sys",
                "for line in sys.stdin:",
                "    cmd = line.strip()",
                "    if cmd == 'quit':",
                "        print('= ', flush=True)",
                "        print('', flush=True)",
                "        break",
                "    if cmd == 'name':",
                "        print('= MockGTP', flush=True)",
                "    elif cmd == 'multi':",
                "        print('= line1', flush=True)",
                "        print('line2', flush=True)",
                "    elif cmd == 'fail':",
                "        print('? bad command', flush=True)",
                "    elif cmd == 'slow':",
                "        import time; time.sleep(2)",
                "        print('= late', flush=True)",
                "    else:",
                "        print('= ' + cmd, flush=True)",
                "    print('', flush=True)",
            ]
        ),
        encoding="utf-8",
    )
    client = GtpClient()
    with pytest.raises(GtpProcessError):
        client.send("name")
    client.start(sys.executable, ["-u", str(script)], startup_timeout_s=5)
    assert client.is_alive()
    assert client.send("name") == "MockGTP"
    assert client.send("echo hi") == "echo hi"
    assert client.send("multi") == "line1\nline2"
    with pytest.raises(GtpCommandError):
        client.send("fail")
    with pytest.raises(GtpTimeoutError):
        client.send("slow", timeout_s=0.1)
    assert client.is_alive() is False
    client.close()
    with pytest.raises(GtpProcessError):
        GtpClient().start(tmp_path / "missing.exe")


def test_gtp_client_uses_no_window_flag_on_windows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = tmp_path / "mock_gtp_window.py"
    script.write_text(
        "\n".join(
            [
                "import sys",
                "for line in sys.stdin:",
                "    if line.strip() == 'quit':",
                "        print('= ', flush=True)",
                "        print('', flush=True)",
                "        break",
                "    print('= ok', flush=True)",
                "    print('', flush=True)",
            ]
        ),
        encoding="utf-8",
    )
    captured: dict[str, int] = {}
    real_popen = subprocess.Popen

    def recording_popen(*args, **kwargs):
        captured["creationflags"] = kwargs.get("creationflags", 0)
        return real_popen(*args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", recording_popen)
    client = GtpClient()
    client.start(sys.executable, ["-u", str(script)])
    assert client.send("ping") == "ok"
    client.close()
    expected = (
        getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if sys.platform == "win32"
        else 0
    )
    assert captured["creationflags"] == expected


def test_kata_engine_lifecycle_and_commands(tmp_path: Path) -> None:
    cfg = make_engine_config(tmp_path)
    transport = FakeTransport(
        {
            "name": "KataGo",
            "boardsize 9": "",
            "clear_board": "",
            "komi 7.5": "",
            "play B E5": "",
            "play W pass": "",
            "kata-set-param maxVisits 200": "",
            "kata-set-param maxTime 1.5": "",
            "genmove W": "E5",
            "final_score": "W+3.5",
        }
    )
    engine = KataGoEngine(cfg, transport=transport)
    engine.start()
    assert transport.started[0][1] == (
        "gtp",
        "-model",
        str(cfg.model_path),
        "-config",
        str(cfg.config_path),
    )
    assert transport.commands[0][0] == "name"

    game_cfg = GameConfig(board_size=9, komi=7.5, difficulty="normal", ko_rule=KoRule.SIMPLE)
    history = [Move(Player.BLACK, Point(4, 4)), Move(Player.WHITE, None)]
    engine.sync_position(history, game_cfg)
    difficulty = Difficulty("normal", "普通", 200, 1.5)
    result = engine.genmove(Player.WHITE, difficulty, game_cfg)
    assert result.move.point == Point(4, 4)
    assert result.resign is False
    assert transport.commands[-1][0] == "genmove W"
    assert ("kata-set-param maxVisits 200", 30.0) in transport.commands
    score = engine.final_score(history, game_cfg)
    assert score == EngineFinalScore(Player.WHITE, 3.5, "W+3.5")
    assert transport.commands[-1][0] == "final_score"

    engine.update_config(EngineConfig(cfg.executable, cfg.model_path, None))
    assert transport.closed == 1
    assert engine.config.config_path is None
    engine.stop()


def test_kata_engine_errors(tmp_path: Path) -> None:
    missing = EngineConfig(tmp_path / "missing.exe", tmp_path / "missing.bin")
    engine = KataGoEngine(missing, transport=FakeTransport({}))
    with pytest.raises(GtpProcessError):
        engine.start()

    cfg = make_engine_config(tmp_path)
    bad = FakeTransport(
        {
            "name": "KataGo",
            "boardsize 9": "",
            "clear_board": "",
            "komi 7.5": "",
            "kata-set-param maxVisits 1": "",
            "kata-set-param maxTime 1": "",
            "genmove B": "not-a-coord",
            "final_score": "garbage",
        }
    )
    engine2 = KataGoEngine(cfg, transport=bad)
    game_cfg = GameConfig(board_size=9)
    diff = Difficulty("d", "d", 1, 1.0)
    with pytest.raises(GtpCommandError):
        engine2.genmove(Player.BLACK, diff, game_cfg)
    with pytest.raises(GtpError):
        engine2.final_score([], game_cfg)

    resign_transport = FakeTransport(
        {
            "name": "KataGo",
            "boardsize 9": "",
            "clear_board": "",
            "komi 7.5": "",
            "kata-set-param maxVisits 1": "",
            "kata-set-param maxTime 1": "",
            "genmove B": "resign",
        }
    )
    engine3 = KataGoEngine(cfg, transport=resign_transport)
    assert engine3.genmove(Player.BLACK, diff, game_cfg).resign is True


@pytest.mark.parametrize(
    "exc",
    [
        GtpTimeoutError("GTP 命令超时：genmove W"),
        GtpProcessError("GTP 进程提前退出（命令：genmove W）"),
        GtpCommandError("genmove W", "非法 genmove 响应"),
    ],
)
def test_kata_engine_propagates_timeout_crash_and_illegal_reply(
    tmp_path: Path, exc: GtpError
) -> None:
    cfg = make_engine_config(tmp_path)

    class FailingTransport(FakeTransport):
        def send(self, command: str, timeout_s: float = 30.0) -> str:
            self.commands.append((command, timeout_s))
            if command.startswith("genmove"):
                raise exc
            return ""

    transport = FailingTransport({"name": "KataGo"})
    engine = KataGoEngine(cfg, transport=transport)
    engine.start()
    diff = Difficulty("d", "d", 1, 1.0)
    with pytest.raises(type(exc)):
        engine.genmove(Player.WHITE, diff, GameConfig(board_size=9))
    # 下一次请求会按需检查存活并重新 start（transport 返回空响应时仍能继续发命令）。
    assert any(command == "genmove W" for command, _ in transport.commands)


def test_kata_engine_treats_empty_genmove_response_as_illegal(
    tmp_path: Path,
) -> None:
    cfg = make_engine_config(tmp_path)
    transport = FakeTransport(
        {
            "name": "KataGo",
            "boardsize 9": "",
            "clear_board": "",
            "komi 7.5": "",
            "kata-set-param maxVisits 1": "",
            "kata-set-param maxTime 1": "",
            "genmove B": "",
        }
    )
    engine = KataGoEngine(cfg, transport=transport)
    game_cfg = GameConfig(board_size=9)
    diff = Difficulty("d", "d", 1, 1.0)
    with pytest.raises(GtpCommandError, match="非法 genmove 响应"):
        engine.genmove(Player.BLACK, diff, game_cfg)


def test_gtp_client_process_exit_while_waiting(tmp_path: Path) -> None:
    script = tmp_path / "crash_gtp.py"
    script.write_text(
        "\n".join(
            [
                "import sys",
                "for line in sys.stdin:",
                "    if line.strip() == 'crash':",
                "        sys.exit(7)",
                "    print('= ok', flush=True)",
                "    print('', flush=True)",
            ]
        ),
        encoding="utf-8",
    )
    client = GtpClient()
    client.start(sys.executable, ["-u", str(script)])
    assert client.send("ping") == "ok"
    with pytest.raises(GtpProcessError, match="提前退出"):
        client.send("crash", timeout_s=2)
    assert client.is_alive() is False
    client.close()


def test_kata_engine_resolves_bare_executable_from_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_exe = tmp_path / "katago.exe"
    fake_exe.write_bytes(b"x")
    model = tmp_path / "model.bin.gz"
    model.write_bytes(b"x")
    monkeypatch.setattr(
        "keyboard_go.application.config.shutil.which",
        lambda name: str(fake_exe) if name == "katago" else None,
    )
    assert resolve_engine_executable(Path("katago")) == fake_exe
    cfg = EngineConfig(Path("katago"), model)
    assert missing_engine_files(cfg) == []
    transport = FakeTransport({"name": "KataGo"})
    engine = KataGoEngine(cfg, transport=transport)
    engine.start()
    assert transport.started[0][0] == str(fake_exe)
    assert transport.started[0][1] == ("gtp", "-model", str(model))


def test_missing_engine_files_reports_each_missing_item(tmp_path: Path) -> None:
    cfg = EngineConfig(
        tmp_path / "missing.exe",
        tmp_path / "missing.bin",
        tmp_path / "missing.cfg",
    )
    missing = missing_engine_files(cfg)
    assert len(missing) == 3
    assert any("可执行文件" in item for item in missing)
    assert any("模型文件" in item for item in missing)
    assert any("配置文件" in item for item in missing)


def test_config_store_and_repository_roundtrip(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path / "config.json")
    default_cfg = store.load()
    assert default_cfg.board_size == 9
    assert default_cfg.difficulty == "normal"
    saved = AppConfig(
        engine=make_engine_config(tmp_path),
        difficulty="hard",
        board_size=13,
        komi=6.5,
        theme="high_contrast",
        onboarding_completed=True,
    )
    store.save(saved)
    assert store.load() == saved
    assert store.load().onboarding_completed is True
    # malformed config falls back to defaults
    (tmp_path / "config.json").write_text("{bad json", encoding="utf-8")
    assert store.load().board_size == 9

    game = GameSession(GameConfig(board_size=9, difficulty="normal"))
    game.start_new_game()
    game.apply_human_move(Point(4, 4))
    game.apply_ai_move(Move(Player.WHITE, Point(3, 3)))
    snapshot = game.to_snapshot()
    repo = GameRepositoryImpl()
    path = tmp_path / "roundtrip.kgsave.json"
    repo.save(path, snapshot)
    loaded = repo.load(path)
    restored = GameSession.from_snapshot(loaded)
    assert restored.current_move_list() == game.current_move_list()
    with pytest.raises(PersistenceError):
        repo.load(tmp_path / "missing.json")
    with pytest.raises(PersistenceError):
        repo.save(tmp_path, snapshot)
    sgf_path = tmp_path / "roundtrip.sgf"
    repo.export_sgf(sgf_path, snapshot)
    sgf_text = sgf_path.read_text(encoding="utf-8")
    assert "SZ[9]" in sgf_text
    restored_sgf = repo.import_sgf(sgf_path, GameConfig(board_size=9, difficulty="normal"))
    assert restored_sgf.moves == snapshot.moves
    with pytest.raises(PersistenceError):
        repo.export_sgf(tmp_path, snapshot)
    with pytest.raises(PersistenceError):
        repo.import_sgf(path, GameConfig())

    payload = snapshot_to_dict(snapshot)
    assert payload["schema_version"] == 1
    assert snapshot_from_dict(payload).moves == snapshot.moves
    assert default_app_config().board_size == 9
    with pytest.raises(ValueError):
        snapshot_from_dict({"schema_version": 99})


def test_logging_setup_writes_rotating_file(tmp_path: Path) -> None:
    logger = setup_logging(tmp_path / "logs")
    logger.info("hello")
    for handler in logger.handlers:
        handler.flush()
    log_file = tmp_path / "logs" / "keyboard-go.log"
    assert log_file.exists()
    assert "hello" in log_file.read_text(encoding="utf-8")
    logger2 = setup_logging(tmp_path / "logs")
    assert logger2 is logger
    assert len([h for h in logger.handlers if getattr(h, "_keyboard_go_handler", False)]) == 1
