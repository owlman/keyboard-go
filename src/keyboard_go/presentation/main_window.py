from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtGui import QCloseEvent, QKeyEvent, QResizeEvent
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from keyboard_go.application.config import (
    AppConfig,
    AppConfigStore,
    default_app_config,
    missing_engine_files,
)
from keyboard_go.application.game_controller import GameController
from keyboard_go.application.game_session import GameConfig, GamePhase, get_difficulty
from keyboard_go.domain.board import Point
from keyboard_go.domain.game_state import GameResult
from keyboard_go.presentation.board_widget import BoardTheme, BoardWidget
from keyboard_go.presentation.dialogs import (
    ConfirmDialog,
    DeadStoneDialog,
    GameOverDialog,
    NewGameDialog,
    SettingsDialog,
    WelcomeDialog,
)
from keyboard_go.presentation.keyboard_controller import (
    BoardAction,
    InputContext,
    KeyboardController,
)


class QtDispatcher(QObject):
    posted = Signal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.posted.connect(self._deliver)

    def post(self, fn: Callable[[], None]) -> None:
        self.posted.emit(fn)

    def _deliver(self, fn: Callable[[], None]) -> None:
        fn()


class MenuOverlay(QFrame):
    action_triggered = Signal(str)
    closed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("menuOverlay")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet(
            "#menuOverlay { background-color: rgba(20, 20, 20, 235); border: 2px solid #777; }"
            "QLabel { color: white; font-size: 22px; }"
            "QPushButton { color: white; background-color: #333; border: 2px solid #666;"
            " padding: 10px 24px; font-size: 18px; min-width: 220px; }"
            "QPushButton:focus { border: 3px solid #1E88E5; background-color: #444; }"
        )
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(14)
        title = QLabel("对局菜单")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        self.buttons: list[QPushButton] = []
        entries = [
            ("继续", "close"),
            ("新建对局 (Ctrl+N)", "new"),
            ("打开对局 (Ctrl+O)", "open"),
            ("保存对局 (Ctrl+S)", "save"),
            ("设置", "settings"),
            ("退出", "quit"),
        ]
        for text, action_id in entries:
            button = QPushButton(text)
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            button.setAutoDefault(False)
            button.clicked.connect(
                lambda checked=False, action=action_id: self.action_triggered.emit(action)
            )
            button.installEventFilter(self)
            layout.addWidget(button, alignment=Qt.AlignmentFlag.AlignCenter)
            self.buttons.append(button)
        self.installEventFilter(self)

    def open_overlay(self) -> None:
        self.show()
        self.raise_()
        if self.buttons:
            self.buttons[0].setFocus()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.KeyPress:
            key_event = event
            key = key_event.key() if isinstance(key_event, QKeyEvent) else None
            if key == Qt.Key.Key_Escape:
                self.closed.emit()
                return True
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                try:
                    index = self.buttons.index(watched)  # type: ignore[arg-type]
                except ValueError:
                    index = 0
                delta = -1 if key == Qt.Key.Key_Up else 1
                self.buttons[(index + delta) % len(self.buttons)].setFocus()
                return True
        return super().eventFilter(watched, event)


class MainWindow(QMainWindow):
    def __init__(
        self,
        controller: GameController,
        app_config: AppConfig | None = None,
        config_store: AppConfigStore | None = None,
        on_config_changed: Callable[[AppConfig], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._controller = controller
        self._app_config = app_config or default_app_config()
        self._config_store = config_store
        self._on_config_changed = on_config_changed
        self._dirty = False
        self._last_status_level = "info"
        self._engine_preflight_message: str | None = None
        self._engine_runtime_error: str | None = None
        self.setWindowTitle("键盘围棋 Keyboard Go")
        self.resize(900, 780)

        self._build_ui()
        self._apply_theme()
        self._keyboard = KeyboardController(self)
        self._keyboard.action_requested.connect(self._handle_board_action)
        self.board.key_event.connect(self._on_board_key_event)
        self.board.key_release_event.connect(self._on_board_key_release)
        self.board.focus_lost.connect(self._keyboard.stop_repeat)
        self.menu_button.installEventFilter(self)
        self.setTabOrder(self.board, self.menu_button)
        self._menu_overlay.closed.connect(self._close_menu)
        self._menu_overlay.action_triggered.connect(self._on_overlay_action)
        self._controller.set_listener(self)
        self._update_engine_preflight()
        self._refresh_ui()

    # ----- construction -----

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        top_bar = QWidget(central)
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(8, 4, 8, 4)
        self.menu_button = QPushButton("菜单", top_bar)
        self.menu_button.setAutoDefault(False)
        self.menu_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.menu_button.clicked.connect(self._toggle_menu)
        top_layout.addWidget(self.menu_button)
        self.hint_label = QLabel(
            "方向键移动   Enter 落子   Space 菜单   P 停一手   R 认输   Ctrl+Z 悔棋",
            top_bar,
        )
        top_layout.addWidget(self.hint_label, 1)
        layout.addWidget(top_bar)

        self.error_banner = QLabel("", central)
        self.error_banner.setObjectName("errorBanner")
        self.error_banner.setWordWrap(True)
        self.error_banner.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.error_banner.hide()
        layout.addWidget(self.error_banner)

        self.board = BoardWidget(central)
        layout.addWidget(self.board, 1)

        self._menu_overlay = MenuOverlay(central)
        self._menu_overlay.hide()

        status_bar = QStatusBar(self)
        self.setStatusBar(status_bar)
        self.status_label = QLabel("", self)
        status_bar.addWidget(self.status_label, 1)
        self.turn_label = QLabel("未开始", self)
        self.captures_label = QLabel("黑方提子 0  白方提子 0", self)
        self.difficulty_label = QLabel("难度：普通", self)
        self.engine_label = QLabel("AI：等待开局", self)
        status_bar.addPermanentWidget(self.turn_label)
        status_bar.addPermanentWidget(self.captures_label)
        status_bar.addPermanentWidget(self.difficulty_label)
        status_bar.addPermanentWidget(self.engine_label)

        game_menu = self.menuBar().addMenu("对局")
        for text, handler in (
            ("新建对局", self._new_game),
            ("打开对局", self._open_game),
            ("保存对局", self._save_game),
            ("导入 SGF…", self._import_sgf),
            ("导出 SGF…", self._export_sgf),
            ("悔棋", self._undo),
            ("停一手", self._pass),
            ("认输", self._resign),
            ("退出", self.close),
        ):
            action = game_menu.addAction(text)
            action.triggered.connect(lambda checked=False, fn=handler: fn())
        settings_menu = self.menuBar().addMenu("设置")
        action = settings_menu.addAction("设置…")
        action.triggered.connect(lambda checked=False: self._open_settings())
        help_menu = self.menuBar().addMenu("帮助")
        action = help_menu.addAction("首次使用引导…")
        action.triggered.connect(lambda checked=False: self._show_onboarding_guide())
        action = help_menu.addAction("操作说明")
        action.triggered.connect(
            lambda checked=False: self._show_status(
                "方向键移动，Enter 落子，Space 菜单，P 停一手，R 认输，Ctrl+Z 悔棋，Tab 切换焦点；菜单支持导入/导出 SGF 与终局调整死子",
                "info",
            )
        )

    # ----- properties -----

    @property
    def board_widget(self) -> BoardWidget:
        return self.board

    @property
    def keyboard_controller(self) -> KeyboardController:
        return self._keyboard

    @property
    def menu_overlay(self) -> MenuOverlay:
        return self._menu_overlay

    @property
    def controller(self) -> GameController:
        return self._controller

    # ----- keyboard events -----

    def _on_board_key_event(self, event: object) -> None:
        if not isinstance(event, QKeyEvent):
            return
        context = (
            InputContext.MENU if self._menu_overlay.isVisible() else InputContext.BOARD
        )
        self._keyboard.handle_key(
            event.key(),
            event.modifiers(),
            auto_repeat=event.isAutoRepeat(),
            context=context,
        )

    def _on_board_key_release(self, event: object) -> None:
        if isinstance(event, QKeyEvent):
            self._keyboard.release_key(event.key())

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.menu_button and event.type() == QEvent.Type.KeyPress:
            key_event = event
            if isinstance(key_event, QKeyEvent):
                if key_event.key() == Qt.Key.Key_Tab:
                    self.board.setFocus()
                    return True
                if key_event.key() == Qt.Key.Key_Escape:
                    self.board.setFocus()
                    return True
        return super().eventFilter(watched, event)

    def _handle_board_action(self, action: object) -> None:
        if not isinstance(action, BoardAction):
            return
        if action is BoardAction.MOVE_UP:
            self._move_cursor(-1, 0)
        elif action is BoardAction.MOVE_DOWN:
            self._move_cursor(1, 0)
        elif action is BoardAction.MOVE_LEFT:
            self._move_cursor(0, -1)
        elif action is BoardAction.MOVE_RIGHT:
            self._move_cursor(0, 1)
        elif action is BoardAction.CONFIRM:
            self._confirm_move()
        elif action is BoardAction.PASS:
            self._pass()
        elif action is BoardAction.RESIGN:
            self._resign()
        elif action is BoardAction.UNDO:
            self._undo()
        elif action is BoardAction.MENU:
            self._toggle_menu()
        elif action is BoardAction.CANCEL:
            if self._menu_overlay.isVisible():
                self._close_menu()
        elif action is BoardAction.NEW_GAME:
            self._new_game()
        elif action is BoardAction.SAVE_GAME:
            self._save_game()
        elif action is BoardAction.OPEN_GAME:
            self._open_game()
        elif action is BoardAction.SWITCH_FOCUS:
            self.menu_button.setFocus()

    def _move_cursor(self, drow: int, dcol: int) -> None:
        session = self._controller.session
        if not session.has_state:
            return
        state = session.state
        size = state.board.size
        current = self.board.cursor_point
        self.board.set_cursor_point(
            Point(
                max(0, min(size - 1, current.row + drow)),
                max(0, min(size - 1, current.col + dcol)),
            )
        )
        self._update_preview()

    def _confirm_move(self) -> None:
        self._clear_engine_runtime_error()
        self.board.clear_illegal_hint()
        cursor = self.board.cursor_point
        ok = self._controller.submit_human_move(cursor)
        if ok:
            self._dirty = True
        elif self._controller.phase is GamePhase.HUMAN_TURN:
            self.board.set_illegal_hint(
                cursor, self._controller.last_message or "非法落子"
            )

    def _pass(self) -> None:
        self._clear_engine_runtime_error()
        self.board.clear_illegal_hint()
        if self._controller.submit_human_pass():
            self._dirty = True

    def _resign(self) -> None:
        self.board.clear_illegal_hint()
        if self._controller.submit_human_resign():
            self._dirty = True

    def _undo(self) -> None:
        self.board.clear_illegal_hint()
        if self._controller.undo():
            self._dirty = True

    # ----- menu / dialogs -----

    def _toggle_menu(self) -> None:
        if self._menu_overlay.isVisible():
            self._close_menu()
        else:
            self._keyboard.stop_repeat()
            central = self.centralWidget()
            if central is not None:
                self._menu_overlay.setGeometry(central.rect())
            self._menu_overlay.open_overlay()

    def _close_menu(self) -> None:
        self._menu_overlay.hide()
        self.board.setFocus()
        self._update_preview()

    def _on_overlay_action(self, action_id: str) -> None:
        if action_id == "close":
            self._close_menu()
            return
        self._menu_overlay.hide()
        if action_id == "new":
            self._new_game()
        elif action_id == "open":
            self._open_game()
        elif action_id == "save":
            self._save_game()
        elif action_id == "settings":
            self._open_settings()
        elif action_id == "quit":
            self.close()

    def _initial_game_config(self) -> GameConfig:
        if self._controller.session.has_state:
            return self._controller.session.config
        return self._app_config.game_config()

    def _show_new_game_dialog(self, initial: GameConfig) -> GameConfig | None:
        dialog = NewGameDialog(initial, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            return dialog.result_config()
        return None

    def _show_settings_dialog(self) -> AppConfig | None:
        dialog = SettingsDialog(self._app_config, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            return dialog.result_config()
        return None

    def _show_welcome_dialog(self) -> bool:
        dialog = WelcomeDialog(self._app_config, self)
        dialog.exec()
        return dialog.configure_requested

    def maybe_show_onboarding(self) -> bool:
        """Show the first-run guide once; return whether it was shown."""
        if self._app_config.onboarding_completed:
            return False
        configure = self._show_welcome_dialog()
        if configure:
            self._open_settings()
        self._mark_onboarding_completed()
        self._refocus_board()
        return True

    def _show_onboarding_guide(self) -> None:
        configure = self._show_welcome_dialog()
        if configure:
            self._open_settings()
        self._refocus_board()

    def _mark_onboarding_completed(self) -> None:
        if self._app_config.onboarding_completed:
            return
        self._app_config = replace(self._app_config, onboarding_completed=True)
        if self._config_store is not None:
            try:
                self._config_store.save(self._app_config)
            except Exception as exc:  # noqa: BLE001
                self._show_status(f"保存配置失败：{exc}", "error")

    def _show_confirm_dialog(self, title: str, message: str) -> bool:
        dialog = ConfirmDialog(self, title=title, message=message)
        return dialog.exec() == QDialog.DialogCode.Accepted

    def _show_game_over_dialog(
        self, result: GameResult | None, failed: bool
    ) -> str:
        dialog = GameOverDialog(result, failed=failed, parent=self)
        dialog.exec()
        if dialog.dead_adjust_requested:
            return "dead"
        if dialog.retry_requested:
            return "retry"
        return ""

    def _choose_save_path(self) -> str:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "保存对局",
            "对局.kgsave.json",
            "Keyboard Go 存档 (*.kgsave.json);;所有文件 (*)",
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        return path

    def _choose_open_path(self) -> str:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "打开对局",
            "",
            "Keyboard Go 存档 (*.kgsave.json);;所有文件 (*)",
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        return path

    def _choose_sgf_save_path(self) -> str:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出 SGF",
            "对局.sgf",
            "SGF 棋谱 (*.sgf);;所有文件 (*)",
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        return path

    def _choose_sgf_open_path(self) -> str:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "导入 SGF",
            "",
            "SGF 棋谱 (*.sgf);;所有文件 (*)",
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        return path

    def _confirm_discard(self, message: str) -> bool:
        if not self._dirty:
            return True
        return self._show_confirm_dialog("确认", message)

    def _new_game(self) -> None:
        if not self._confirm_discard("当前对局尚未保存，确定要新建对局吗？"):
            self._refocus_board()
            return
        config = self._show_new_game_dialog(self._initial_game_config())
        if config is not None and self._controller.new_game(config):
            self._dirty = False
            self.board.clear_illegal_hint()
        self._refocus_board()

    def _save_game(self) -> None:
        if self._controller.phase not in (GamePhase.HUMAN_TURN, GamePhase.GAME_OVER):
            self._controller.save_game(Path(""))
            self._refocus_board()
            return
        path_text = self._choose_save_path()
        if not path_text:
            self._refocus_board()
            return
        path_text = str(path_text)
        if not path_text.endswith(".kgsave.json"):
            path_text += ".kgsave.json"
        if self._controller.save_game(Path(path_text)):
            self._dirty = False
        self._refocus_board()

    def _open_game(self) -> None:
        if self._controller.phase is GamePhase.AI_THINKING:
            self._controller.open_game(Path(""))
            self._refocus_board()
            return
        if not self._confirm_discard("当前对局尚未保存，确定要打开其他存档吗？"):
            self._refocus_board()
            return
        path_text = self._choose_open_path()
        if path_text and self._controller.open_game(Path(path_text)):
            self._dirty = False
            self.board.clear_illegal_hint()
        self._refocus_board()

    def _export_sgf(self) -> None:
        if self._controller.phase not in (GamePhase.HUMAN_TURN, GamePhase.GAME_OVER):
            self._controller.save_sgf(Path(""))
            self._refocus_board()
            return
        path_text = self._choose_sgf_save_path()
        if not path_text:
            self._refocus_board()
            return
        path_text = str(path_text)
        if not path_text.lower().endswith(".sgf"):
            path_text += ".sgf"
        self._controller.save_sgf(Path(path_text))
        self._refocus_board()

    def _import_sgf(self) -> None:
        if self._controller.phase is GamePhase.AI_THINKING:
            self._controller.open_sgf(Path(""))
            self._refocus_board()
            return
        if not self._confirm_discard("当前对局尚未保存，确定要导入 SGF 棋谱吗？"):
            self._refocus_board()
            return
        path_text = self._choose_sgf_open_path()
        if path_text and self._controller.open_sgf(Path(path_text)):
            self._dirty = False
            self.board.clear_illegal_hint()
        self._refocus_board()

    def _adjust_dead_stones(self) -> None:
        session = self._controller.session
        if not session.has_state:
            return
        dialog = DeadStoneDialog(
            session.state, self._controller.dead_stones, self
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._controller.rescore_with_dead_stones(
                dialog.selected_dead_stones()
            )

    def _open_settings(self) -> None:
        new_config = self._show_settings_dialog()
        if new_config is not None:
            self._app_config = new_config
            self._apply_theme()
            if self._config_store is not None:
                try:
                    self._config_store.save(new_config)
                except Exception as exc:  # noqa: BLE001
                    self._show_status(f"保存配置失败：{exc}", "error")
            if self._on_config_changed is not None:
                self._on_config_changed(new_config)
            self._update_engine_preflight()
            self._refresh_ui()
            self._show_status("设置已保存", "info")
        self._refocus_board()

    def _refocus_board(self) -> None:
        if not self._menu_overlay.isVisible():
            self.board.setFocus()
        self._update_preview()

    def _apply_theme(self) -> None:
        theme = (
            BoardTheme.high_contrast()
            if self._app_config.theme == "high_contrast"
            else BoardTheme.classic()
        )
        self.board.set_theme(theme)

    # ----- controller listener -----

    def on_state_changed(self, state: object) -> None:
        del state
        self.board.clear_illegal_hint()
        self._refresh_ui()

    def on_phase_changed(self, phase: GamePhase) -> None:
        del phase
        if self._controller.phase is not GamePhase.HUMAN_TURN:
            self._keyboard.stop_repeat()
        self._refresh_ui()

    def on_ai_thinking_changed(self, thinking: bool) -> None:
        del thinking
        self._refresh_ui()

    def on_status_message(self, text: str, level: str) -> None:
        self._show_status(text, level)

    def _update_engine_preflight(self) -> None:
        missing = missing_engine_files(self._app_config.engine)
        if missing:
            self._engine_preflight_message = (
                "AI 引擎尚未配置：未找到 "
                + "；".join(missing)
                + "。当前每步落子都会因 AI 无法应手而撤回；"
                "请按 Space 打开菜单 → 设置… 配置 KataGo 路径，"
                "或在「帮助」菜单中打开首次使用引导。"
            )
            self._engine_runtime_error = None
            self._show_error_banner(self._engine_preflight_message, level="warning")
        else:
            self._engine_preflight_message = None
            self._engine_runtime_error = None
            self.error_banner.hide()

    def _clear_engine_runtime_error(self) -> None:
        if self._engine_runtime_error is None:
            return
        self._engine_runtime_error = None
        if self._engine_preflight_message is not None:
            self._show_error_banner(self._engine_preflight_message, level="warning")
        else:
            self.error_banner.hide()

    def _show_error_banner(self, text: str, level: str = "error") -> None:
        if level == "warning":
            style = (
                "QLabel { background-color: #FFF3CD; color: #7A4B00;"
                " border: 1px solid #F0C36D; border-radius: 4px;"
                " padding: 8px 10px; margin: 4px 8px; }"
            )
        else:
            style = (
                "QLabel { background-color: #FDECEA; color: #8B1E1E;"
                " border: 1px solid #F5C2C0; border-radius: 4px;"
                " padding: 8px 10px; margin: 4px 8px; }"
            )
        self.error_banner.setStyleSheet(style)
        self.error_banner.setText(text)
        self.error_banner.show()

    def on_game_over(
        self, result: GameResult | None, pending_score: bool
    ) -> None:
        if pending_score:
            self._show_status("终局计分中，请稍候…", "info")
            return
        if result is None:
            self._show_status("终局结果计算失败", "error")
            action = self._show_game_over_dialog(None, True)
            if action == "retry":
                self._controller.retry_final_score()
            self._refocus_board()
            return
        if result.reason == "resign":
            winner_name = "黑方" if result.winner.value == "black" else "白方"
            self._show_status(f"{winner_name}中盘胜", "info")
        else:
            winner_name = "黑方" if result.winner.value == "black" else "白方"
            self._show_status(f"{winner_name}胜 {result.margin:g} 目", "info")
        action = self._show_game_over_dialog(result, False)
        if action == "dead":
            self._adjust_dead_stones()
        elif action == "retry":
            self._controller.retry_final_score()
        self._refocus_board()

    def _show_status(self, text: str, level: str) -> None:
        self._last_status_level = level
        self.status_label.setText(text)
        self.statusBar().showMessage(text)
        if level == "error":
            engine_related = any(
                marker in text for marker in ("KataGo", "AI 思考失败", "终局")
            )
            if engine_related:
                self._engine_runtime_error = text
                if self._engine_preflight_message is None:
                    self.engine_label.setText("AI：异常")
                self._show_error_banner(text, level="error")

    def _refresh_ui(self) -> None:
        session = self._controller.session
        if not session.has_state:
            self.board.clear_game_state()
            self.turn_label.setText("未开始")
            self.engine_label.setText("AI：等待开局")
            self._update_preview()
            return
        state = session.state
        phase = self._controller.phase
        self.board.set_game_state(state)
        self.board.set_interaction_enabled(phase is GamePhase.HUMAN_TURN)
        self._update_preview()
        turn_text = {
            GamePhase.HUMAN_TURN: "轮到你（黑方）",
            GamePhase.AI_THINKING: "AI 思考中…",
            GamePhase.VALIDATING: "校验中…",
            GamePhase.GAME_OVER: "对局结束",
            GamePhase.IDLE: "未开始",
        }[phase]
        self.turn_label.setText(turn_text)
        self.captures_label.setText(
            f"黑方提子 {state.captures[0]}  白方提子 {state.captures[1]}"
        )
        difficulty = get_difficulty(session.config.difficulty)
        self.difficulty_label.setText(f"难度：{difficulty.label}")
        if self._engine_preflight_message is not None:
            self.engine_label.setText("AI：未配置")
        elif phase is GamePhase.AI_THINKING or self._controller.is_thinking:
            self.engine_label.setText("AI：思考中…")
        elif phase is GamePhase.GAME_OVER:
            self.engine_label.setText("AI：对局结束")
        elif phase is GamePhase.IDLE:
            self.engine_label.setText("AI：等待开局")
        elif self._engine_runtime_error is not None:
            self.engine_label.setText("AI：异常")
        else:
            self.engine_label.setText("AI：就绪")
        self.setWindowTitle(
            f"键盘围棋 keyboard-go — {state.board.size} 路 — {difficulty.label}"
        )

    def _update_preview(self) -> None:
        session = self._controller.session
        if not session.has_state:
            self.board.set_preview_visible(False)
            return
        enabled = self._controller.phase is GamePhase.HUMAN_TURN
        self.board.set_interaction_enabled(enabled)
        self.board.set_preview_visible(enabled)

    # ----- window events -----

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if hasattr(self, "_menu_overlay"):
            central = self.centralWidget()
            if central is not None:
                self._menu_overlay.setGeometry(central.rect())

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._confirm_discard("当前对局尚未保存，确定要退出吗？"):
            event.ignore()
            return
        self._controller.shutdown()
        event.accept()


def create_application_instance() -> QApplication:
    instance = QApplication.instance()
    if instance is None:
        return QApplication([])
    if isinstance(instance, QApplication):
        return instance
    raise RuntimeError("QApplication instance is not compatible")
