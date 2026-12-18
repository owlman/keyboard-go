from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog
from tests.conftest import FakeEngine, make_controller, white_point

from keyboard_go.application.config import EngineConfig
from keyboard_go.application.game_session import GameConfig, GamePhase
from keyboard_go.domain.board import Player, Point
from keyboard_go.infrastructure.persistence import AppConfig, ConfigStore, default_app_config
from keyboard_go.presentation.board_widget import BoardTheme, BoardWidget, star_points
from keyboard_go.presentation.dialogs import (
    KATAGO_DOWNLOAD_URL,
    ConfirmDialog,
    GameOverDialog,
    NewGameDialog,
    SettingsDialog,
    WelcomeDialog,
)
from keyboard_go.presentation.keyboard_controller import (
    BoardAction,
    InputContext,
    KeyboardController,
    map_key,
)
from keyboard_go.presentation.main_window import MainWindow, QtDispatcher


def test_keyboard_mapping_and_context(qapp, monkeypatch) -> None:
    keyboard = KeyboardController(repeat_delay_ms=10, repeat_interval_ms=10)
    emitted: list[BoardAction] = []
    keyboard.action_requested.connect(emitted.append)
    assert map_key(int(Qt.Key.Key_Up), Qt.KeyboardModifier.NoModifier) is BoardAction.MOVE_UP
    assert map_key(int(Qt.Key.Key_Up), Qt.KeyboardModifier.ControlModifier) is None
    assert map_key(int(Qt.Key.Key_Z), Qt.KeyboardModifier.ControlModifier) is BoardAction.UNDO
    assert map_key(int(Qt.Key.Key_Z), Qt.KeyboardModifier.AltModifier) is None
    assert map_key(int(Qt.Key.Key_P), Qt.KeyboardModifier.NoModifier) is BoardAction.PASS
    assert map_key(int(Qt.Key.Key_Space), Qt.KeyboardModifier.NoModifier) is BoardAction.MENU

    assert keyboard.handle_key(int(Qt.Key.Key_Return)) is BoardAction.CONFIRM
    assert keyboard.handle_key(int(Qt.Key.Key_Left), context=InputContext.MENU) is None
    assert emitted == [BoardAction.CONFIRM]
    assert keyboard.is_repeating is False
    # Auto-repeat is ignored by KeyboardController.
    assert keyboard.handle_key(int(Qt.Key.Key_Right), auto_repeat=True) is None
    # Overflow clamping is handled in MainWindow; board widget itself clamps points.
    board = BoardWidget()
    board.resize(400, 400)
    board.set_cursor_point(Point(-5, 99))
    assert board.cursor_point == Point(0, 8)
    keyboard.release_key(int(Qt.Key.Key_Right))
    keyboard.stop_repeat()


def test_board_widget_state_preview_theme_and_paint(qtbot) -> None:
    board = BoardWidget()
    qtbot.addWidget(board)
    board.resize(480, 480)
    board.show()
    assert board.interaction_enabled is False
    assert board.preview_visible is False
    assert star_points(9) == [
        Point(2, 2), Point(2, 6), Point(6, 2), Point(6, 6), Point(4, 4)
    ]
    assert star_points(13)[-1] == Point(6, 6)
    assert len(star_points(19)) == 9
    assert star_points(7) == []

    controller, _, _, session = make_controller([white_point(8, 8)])
    board.set_game_state(session.state)
    board.set_cursor_point(Point(4, 4))
    board.set_interaction_enabled(True)
    board.set_preview_visible(True)
    board.set_theme(BoardTheme.high_contrast())
    assert board.theme.name == "high_contrast"
    pixel = board.point_to_pixel(Point(4, 4))
    assert 0 < pixel.x() < board.width()
    assert 0 < pixel.y() < board.height()
    image = board.grab().toImage()
    assert not image.isNull()
    # Center cursor square should differ from the empty board background.
    bg = image.pixelColor(
        int(board.point_to_pixel(Point(0, 0)).x()),
        int(board.point_to_pixel(Point(0, 0)).y()),
    )
    assert bg.isValid()
    board.set_illegal_hint(Point(4, 4), "该位置已有棋子")
    assert board.illegal_hint == (Point(4, 4), "该位置已有棋子")
    board.clear_illegal_hint()
    assert board.illegal_hint is None
    board.set_interaction_enabled(False)
    assert board.preview_visible is False
    board.set_interaction_enabled(True)
    board.set_preview_visible(True)
    board.clear_game_state()
    assert board.preview_visible is False


@pytest.fixture
def window(qtbot, tmp_path: Path, monkeypatch):
    engine = FakeEngine([white_point(8, 8), white_point(8, 7), white_point(8, 6)])
    controller, _, _, session = make_controller(
        config=GameConfig(board_size=9, difficulty="normal"), engine=engine
    )
    # 使用 QtDispatcher 让 controller 的通知通过 Qt 事件循环投递。
    controller._dispatcher = QtDispatcher()
    store = ConfigStore(tmp_path / "config.json")
    win = MainWindow(controller, app_config=default_app_config(), config_store=store)
    monkeypatch.setattr(win, "_show_game_over_dialog", lambda result, failed: False)
    # teardown 时 qtbot 会关闭窗口，脏局面的退出确认不能阻塞在模态 exec()。
    monkeypatch.setattr(win, "_show_confirm_dialog", lambda *args, **kwargs: True)
    qtbot.addWidget(win)
    win.show()
    qtbot.wait(10)
    return win, controller, engine, store, tmp_path, monkeypatch


def test_main_window_keyboard_play_illegal_hint_menu_and_pass(
    qtbot, window
) -> None:
    win, controller, engine, store, tmp_path, monkeypatch = window
    board = win.board_widget
    assert controller.phase is GamePhase.HUMAN_TURN
    assert board.cursor_point == Point(0, 0)
    qtbot.keyClick(board, Qt.Key.Key_Right)
    assert board.cursor_point == Point(0, 1)
    qtbot.keyClick(board, Qt.Key.Key_Return)
    qtbot.wait(20)
    assert controller.phase is GamePhase.HUMAN_TURN
    assert controller.session.state.board.get(Point(0, 1)) is Player.BLACK
    assert controller.session.state.board.get(Point(8, 8)) is Player.WHITE
    assert win.turn_label.text() == "轮到你（黑方）"
    assert win.captures_label.text().startswith("黑方提子")

    # 落子到已有棋子的位置 -> 非法提示，光标位置不变，棋盘状态不变。
    board.set_cursor_point(Point(0, 1))
    qtbot.keyClick(board, Qt.Key.Key_Return)
    qtbot.wait(10)
    assert board.illegal_hint == (Point(0, 1), "该位置已有棋子")
    assert win.status_label.text() == "该位置已有棋子"
    assert controller.phase is GamePhase.HUMAN_TURN

    # Space 打开菜单，Escape 关闭；菜单打开时棋盘按键不再驱动落子。
    qtbot.keyClick(board, Qt.Key.Key_Space)
    qtbot.wait(10)
    assert win.menu_overlay.isVisible()
    qtbot.keyClick(win.menu_overlay.buttons[0], Qt.Key.Key_Escape)
    qtbot.wait(10)
    assert not win.menu_overlay.isVisible()

    # Pass -> AI 默认返回 pass（当前 FakeEngine 配置的是白棋点位，先放一枚合法落子后再测试）
    # 这里直接验证 P 键连接到 submit_human_pass，通过 monkeypatch 观察调用。
    calls: list[bool] = []
    monkeypatch.setattr(controller, "submit_human_pass", lambda: calls.append(True) or True)
    qtbot.keyClick(board, Qt.Key.Key_P)
    qtbot.wait(10)
    assert calls == [True]


def test_main_window_undo_resign_new_game_and_dialogs(
    qtbot, window
) -> None:
    win, controller, engine, store, tmp_path, monkeypatch = window
    board = win.board_widget
    board.set_cursor_point(Point(4, 4))
    qtbot.keyClick(board, Qt.Key.Key_Return)
    qtbot.wait(20)
    assert controller.session.state.board.get(Point(4, 4)) is Player.BLACK
    assert controller.session.can_undo()
    qtbot.keyClick(board, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    qtbot.wait(20)
    assert controller.session.state.board.get(Point(4, 4)) is None
    assert controller.session.state.board.get(Point(8, 8)) is None

    monkeypatch.setattr(win, "_show_confirm_dialog", lambda *a, **k: True)
    monkeypatch.setattr(win, "_show_new_game_dialog", lambda cfg: GameConfig(board_size=13, difficulty="easy", komi=6.5))
    win._new_game()
    qtbot.wait(20)
    assert controller.session.state.board.size == 13
    assert win.board_widget.board_size == 13
    assert win.status_label.text() == "新对局开始，黑方先手"

    # 认输：确认对话框放行 -> 对局结束
    qtbot.keyClick(board, Qt.Key.Key_R)
    qtbot.wait(20)
    assert controller.phase is GamePhase.GAME_OVER
    assert "白方中盘胜" in win.status_label.text()
    assert controller.session.state.result is not None
    assert controller.session.state.result.winner is Player.WHITE

    # 对话框结果与校验（非阻塞地直接实例化）
    new_dialog = NewGameDialog(GameConfig(board_size=19))
    new_dialog.board_combo.setCurrentIndex(new_dialog.board_combo.findData(9))
    new_dialog.difficulty_combo.setCurrentIndex(new_dialog.difficulty_combo.findData("hard"))
    new_dialog.komi_spin.setValue(7.5)
    res = new_dialog.result_config()
    assert res.board_size == 9 and res.difficulty == "hard" and res.komi == 7.5
    assert new_dialog.ok_button is not None and new_dialog.ok_button.text() == "开始"

    settings_dialog = SettingsDialog(default_app_config())
    settings_dialog.executable_edit.setText("")
    settings_dialog.accept()
    assert "不能为空" in settings_dialog.error_label.text()
    assert settings_dialog.result() != QDialog.DialogCode.Accepted
    settings_dialog.executable_edit.setText(str(tmp_path / "missing.exe"))
    settings_dialog.model_edit.setText(str(tmp_path / "missing.bin.gz"))
    settings_dialog.accept()
    assert "不存在" in settings_dialog.error_label.text()
    assert settings_dialog.result() != QDialog.DialogCode.Accepted

    confirm_dialog = ConfirmDialog(title="确认", message="测试")
    assert confirm_dialog.windowTitle() == "确认"

    over_dialog = GameOverDialog(controller.session.state.result)
    assert over_dialog.windowTitle() == "对局结束"


def test_welcome_dialog_and_first_run_onboarding(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    opened: list[str] = []
    dialog = WelcomeDialog(
        default_app_config(),
        open_url=lambda url: opened.append(url) or True,
    )
    qtbot.addWidget(dialog)
    assert "尚未配置" in dialog.status_label.text()
    assert "可执行文件" in dialog.status_label.text()
    dialog.download_button.click()
    assert opened == [KATAGO_DOWNLOAD_URL]
    dialog.later_button.click()
    assert dialog.result() == QDialog.DialogCode.Rejected

    exe = tmp_path / "katago.exe"
    model = tmp_path / "model.bin.gz"
    exe.write_bytes(b"x")
    model.write_bytes(b"x")
    ready_config = AppConfig(
        engine=EngineConfig(executable=exe, model_path=model),
        onboarding_completed=False,
    )
    ready_dialog = WelcomeDialog(ready_config)
    qtbot.addWidget(ready_dialog)
    assert "已就绪" in ready_dialog.status_label.text()
    ready_dialog.configure_button.click()
    assert ready_dialog.configure_requested is True
    assert ready_dialog.result() == QDialog.DialogCode.Accepted

    # MainWindow 首次启动只引导一次；选择配置时打开设置并落盘完成标记。
    settings_dialog = SettingsDialog(ready_config)
    settings_dialog.executable_edit.setText(str(exe))
    settings_dialog.model_edit.setText(str(model))
    settings_dialog.accept()
    assert settings_dialog.result() == QDialog.DialogCode.Accepted
    assert settings_dialog.result_config().onboarding_completed is False

    engine = FakeEngine([])
    controller, _, _, _ = make_controller(engine=engine)
    controller._dispatcher = QtDispatcher()
    store = ConfigStore(tmp_path / "onboarding-config.json")
    win = MainWindow(controller, app_config=default_app_config(), config_store=store)
    monkeypatch.setattr(win, "_show_confirm_dialog", lambda *args, **kwargs: True)
    qtbot.addWidget(win)
    monkeypatch.setattr(win, "_show_welcome_dialog", lambda: True)
    opened_settings: list[bool] = []
    monkeypatch.setattr(
        win, "_show_settings_dialog", lambda: opened_settings.append(True) or ready_config
    )
    assert win.maybe_show_onboarding() is True
    assert opened_settings == [True]
    assert store.load().onboarding_completed is True
    assert win.maybe_show_onboarding() is False


def test_main_window_13_board_input_and_sgf_roundtrip(
    qtbot, window, tmp_path: Path
) -> None:
    win, controller, engine, store, base_tmp, monkeypatch = window
    monkeypatch.setattr(
        win,
        "_show_new_game_dialog",
        lambda cfg: GameConfig(board_size=13, difficulty="easy", komi=6.5),
    )
    monkeypatch.setattr(win, "_show_confirm_dialog", lambda *a, **k: True)
    win._new_game()
    qtbot.wait(10)
    board = win.board_widget
    assert board.board_size == 13
    assert board.cursor_point == Point(0, 0)
    for _ in range(12):
        qtbot.keyClick(board, Qt.Key.Key_Right)
    for _ in range(12):
        qtbot.keyClick(board, Qt.Key.Key_Down)
    assert board.cursor_point == Point(12, 12)
    qtbot.keyClick(board, Qt.Key.Key_Return)
    qtbot.wait(20)
    assert controller.session.state.board.get(Point(12, 12)) is Player.BLACK
    assert controller.session.state.board.get(Point(8, 8)) is Player.WHITE

    sgf_path = tmp_path / "gui_13.sgf"
    monkeypatch.setattr(win, "_choose_sgf_save_path", lambda: str(sgf_path))
    win._export_sgf()
    assert sgf_path.exists()
    text = sgf_path.read_text(encoding="utf-8")
    assert "SZ[13]" in text
    assert "KM[6.5]" in text

    # 新建一个 9 路对局后重新导入 13 路 SGF。
    monkeypatch.setattr(
        win,
        "_show_new_game_dialog",
        lambda cfg: GameConfig(board_size=9, difficulty="normal", komi=7.5),
    )
    win._new_game()
    assert controller.session.state.board.size == 9
    monkeypatch.setattr(win, "_choose_sgf_open_path", lambda: str(sgf_path))
    win._import_sgf()
    qtbot.wait(20)
    assert controller.session.state.board.size == 13
    assert board.board_size == 13
    assert controller.session.state.board.get(Point(12, 12)) is Player.BLACK


def test_main_window_dead_stones_dialog_and_rescore(
    qtbot, window, monkeypatch
) -> None:
    win, controller, engine, store, tmp_path, monkeypatch = window
    board = win.board_widget
    board.set_cursor_point(Point(4, 4))
    qtbot.keyClick(board, Qt.Key.Key_Return)
    qtbot.wait(20)
    board.set_cursor_point(Point(8, 8))
    # FakeEngine 还有 3 个白棋落子，连续 Pass 直到 AI 也 Pass 形成双方连续 Pass。
    for _ in range(3):
        qtbot.keyClick(board, Qt.Key.Key_P)
        qtbot.wait(20)
    assert controller.phase is GamePhase.GAME_OVER
    assert controller.session.state.result is not None

    from keyboard_go.presentation.dialogs import DeadStoneDialog

    dialog = DeadStoneDialog(controller.session.state, controller.dead_stones)
    assert len(dialog._checks) == 2
    # 勾选白方棋块，确认对话框返回对应死子集合。
    dialog._checks[0][0].setChecked(True)
    selected = dialog.selected_dead_stones()
    assert selected
    assert controller.rescore_with_dead_stones(selected) is True
    assert controller.dead_stones == selected
    assert "重新计算终局结果" in win.status_label.text()


def test_main_window_engine_preflight_banner_and_recovery(
    qtbot, window
) -> None:
    win, controller, engine, store, tmp_path, monkeypatch = window
    assert win.engine_label.text() == "AI：未配置"
    assert win.error_banner.isVisible()
    assert "未找到 KataGo 可执行文件" in win.error_banner.text()
    assert "设置" in win.error_banner.text()

    # 运行时引擎错误同样进入持续可见横幅，不再只写一行容易错过的状态栏。
    win.on_status_message(
        "AI 思考失败（未找到 KataGo 可执行文件：katago），已撤回刚才的落子，请检查 KataGo 设置后重试",
        "error",
    )
    qtbot.wait(10)
    assert win.error_banner.isVisible()
    assert "AI 思考失败" in win.error_banner.text()

    # 在设置中指向真实存在的文件后，启动预检横幅消失、状态恢复为就绪。
    exe = tmp_path / "katago.exe"
    model = tmp_path / "model.bin.gz"
    exe.write_bytes(b"x")
    model.write_bytes(b"x")
    fixed_cfg = AppConfig(
        engine=EngineConfig(executable=exe, model_path=model),
        difficulty="normal",
        board_size=9,
        komi=7.5,
        theme="classic",
    )
    monkeypatch.setattr(win, "_show_settings_dialog", lambda: fixed_cfg)
    win._open_settings()
    qtbot.wait(10)
    assert not win.error_banner.isVisible()
    assert win.engine_label.text() == "AI：就绪"


def test_main_window_settings_theme_and_save_open(
    qtbot, window, tmp_path: Path
) -> None:
    win, controller, engine, store, base_tmp, monkeypatch = window
    # reconnect callback via config change method: settings dialog monkeypatch
    new_cfg = AppConfig(
        engine=default_app_config().engine,
        difficulty="hard",
        board_size=9,
        komi=6.5,
        theme="high_contrast",
    )
    monkeypatch.setattr(win, "_show_settings_dialog", lambda: new_cfg)
    win._open_settings()
    qtbot.wait(10)
    assert win.board_widget.theme.name == "high_contrast"
    assert store.load().theme == "high_contrast"
    assert win.status_label.text() == "设置已保存"

    board = win.board_widget
    board.set_cursor_point(Point(4, 4))
    qtbot.keyClick(board, Qt.Key.Key_Return)
    qtbot.wait(20)
    save_path = tmp_path / "gui.kgsave.json"
    monkeypatch.setattr(win, "_choose_save_path", lambda: str(save_path))
    monkeypatch.setattr(win, "_show_confirm_dialog", lambda *a, **k: True)
    win._save_game()
    assert save_path.exists()
    assert win._dirty is False

    win._new_game  # noqa: B018 - ensure bound method exists
    monkeypatch.setattr(win, "_show_new_game_dialog", lambda cfg: GameConfig(board_size=9, difficulty="normal"))
    win._new_game()
    assert controller.session.state.board.get(Point(4, 4)) is None

    monkeypatch.setattr(win, "_choose_open_path", lambda: str(save_path))
    win._open_game()
    qtbot.wait(20)
    assert controller.session.state.board.get(Point(4, 4)) is Player.BLACK
    assert controller.session.state.board.get(Point(8, 8)) is Player.WHITE
    assert win._dirty is False
