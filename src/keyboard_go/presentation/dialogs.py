from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from keyboard_go.application.config import AppConfig, EngineConfig
from keyboard_go.application.game_session import DEFAULT_DIFFICULTIES, GameConfig
from keyboard_go.domain.board import Player, Point
from keyboard_go.domain.game_state import GameResult, GameState
from keyboard_go.domain.scoring import list_stone_groups


def _make_button_box(dialog: QDialog, ok_text: str = "确定") -> QDialogButtonBox:
    box = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    ok_button = box.button(QDialogButtonBox.StandardButton.Ok)
    cancel_button = box.button(QDialogButtonBox.StandardButton.Cancel)
    if ok_button is not None:
        ok_button.setText(ok_text)
        ok_button.setAutoDefault(True)
    if cancel_button is not None:
        cancel_button.setText("取消")
        cancel_button.setAutoDefault(False)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    return box


class NewGameDialog(QDialog):
    def __init__(
        self, initial_config: GameConfig | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        config = initial_config or GameConfig()
        self.setWindowTitle("新建对局")
        self.setModal(True)
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.board_combo = QComboBox()
        for size in (9, 13, 19):
            self.board_combo.addItem(f"{size} 路", size)
        index = self.board_combo.findData(config.board_size)
        if index >= 0:
            self.board_combo.setCurrentIndex(index)

        self.difficulty_combo = QComboBox()
        for name in ("easy", "normal", "hard"):
            difficulty = DEFAULT_DIFFICULTIES[name]
            self.difficulty_combo.addItem(difficulty.label, name)
        diff_index = self.difficulty_combo.findData(config.difficulty)
        if diff_index >= 0:
            self.difficulty_combo.setCurrentIndex(diff_index)

        self.komi_spin = QDoubleSpinBox()
        self.komi_spin.setRange(0.0, 20.0)
        self.komi_spin.setDecimals(1)
        self.komi_spin.setSingleStep(0.5)
        self.komi_spin.setValue(config.komi)

        self.human_label = QLabel("黑棋（先手）")
        form.addRow("棋盘大小", self.board_combo)
        form.addRow("AI 难度", self.difficulty_combo)
        form.addRow("贴目", self.komi_spin)
        form.addRow("人类执子", self.human_label)
        layout.addLayout(form)

        self.buttons = _make_button_box(self, ok_text="开始")
        self.ok_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.cancel_button = self.buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if self.ok_button is not None:
            self.ok_button.setDefault(True)
        layout.addWidget(self.buttons)
        self._ko_rule = config.ko_rule

    def result_config(self) -> GameConfig:
        board_size = self.board_combo.currentData()
        difficulty = self.difficulty_combo.currentData()
        return GameConfig(
            board_size=int(board_size),
            komi=float(self.komi_spin.value()),
            difficulty=str(difficulty),
            ko_rule=self._ko_rule,
            human_color=Player.BLACK,
        )


class SettingsDialog(QDialog):
    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._initial = config
        self.setWindowTitle("设置")
        self.setModal(True)
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.executable_edit = QLineEdit(str(config.engine.executable))
        self.executable_edit.setPlaceholderText("katago 可执行文件路径")
        self.executable_browse = QPushButton("浏览…")
        self.executable_browse.setAutoDefault(False)
        self.executable_browse.clicked.connect(self._browse_executable)
        layout_row_exec = _row_with_button(self.executable_edit, self.executable_browse)
        form.addRow("KataGo 可执行文件", layout_row_exec)

        self.model_edit = QLineEdit(str(config.engine.model_path))
        self.model_edit.setPlaceholderText("KataGo 模型文件路径")
        self.model_browse = QPushButton("浏览…")
        self.model_browse.setAutoDefault(False)
        self.model_browse.clicked.connect(self._browse_model)
        form.addRow("KataGo 模型文件", _row_with_button(self.model_edit, self.model_browse))

        self.config_edit = QLineEdit(
            str(config.engine.config_path) if config.engine.config_path is not None else ""
        )
        self.config_edit.setPlaceholderText("可选：KataGo 配置文件路径")
        self.config_browse = QPushButton("浏览…")
        self.config_browse.setAutoDefault(False)
        self.config_browse.clicked.connect(self._browse_config)
        form.addRow("KataGo 配置文件", _row_with_button(self.config_edit, self.config_browse))

        self.board_combo = QComboBox()
        for size in (9, 13, 19):
            self.board_combo.addItem(f"{size} 路", size)
        idx = self.board_combo.findData(config.board_size)
        if idx >= 0:
            self.board_combo.setCurrentIndex(idx)

        self.difficulty_combo = QComboBox()
        for name in ("easy", "normal", "hard"):
            self.difficulty_combo.addItem(DEFAULT_DIFFICULTIES[name].label, name)
        idx = self.difficulty_combo.findData(config.difficulty)
        if idx >= 0:
            self.difficulty_combo.setCurrentIndex(idx)

        self.komi_spin = QDoubleSpinBox()
        self.komi_spin.setRange(0.0, 20.0)
        self.komi_spin.setDecimals(1)
        self.komi_spin.setSingleStep(0.5)
        self.komi_spin.setValue(config.komi)

        self.theme_combo = QComboBox()
        self.theme_combo.addItem("经典", "classic")
        self.theme_combo.addItem("高对比度", "high_contrast")
        idx = self.theme_combo.findData(config.theme)
        if idx >= 0:
            self.theme_combo.setCurrentIndex(idx)

        form.addRow("默认棋盘大小", self.board_combo)
        form.addRow("默认难度", self.difficulty_combo)
        form.addRow("默认贴目", self.komi_spin)
        form.addRow("配色主题", self.theme_combo)
        layout.addLayout(form)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #D32F2F;")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        self.buttons = _make_button_box(self, ok_text="保存")
        self.ok_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.cancel_button = self.buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if self.ok_button is not None:
            self.ok_button.setDefault(True)
        layout.addWidget(self.buttons)

    def _browse_executable(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择 KataGo 可执行文件",
            self.executable_edit.text(),
            "可执行文件 (*.exe);;所有文件 (*)",
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        if path:
            self.executable_edit.setText(path)

    def _browse_model(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择 KataGo 模型文件",
            self.model_edit.text(),
            "模型文件 (*.bin.gz *.txt *.onnx);;所有文件 (*)",
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        if path:
            self.model_edit.setText(path)

    def _browse_config(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择 KataGo 配置文件",
            self.config_edit.text(),
            "配置文件 (*.cfg);;所有文件 (*)",
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        if path:
            self.config_edit.setText(path)

    def accept(self) -> None:
        if not self.executable_edit.text().strip() or not self.model_edit.text().strip():
            self.error_label.setText("可执行文件和模型路径不能为空")
            return
        super().accept()

    def result_config(self) -> AppConfig:
        exe_text = self.executable_edit.text().strip()
        model_text = self.model_edit.text().strip()
        cfg_text = self.config_edit.text().strip()
        engine = EngineConfig(
            executable=Path(exe_text),
            model_path=Path(model_text),
            config_path=Path(cfg_text) if cfg_text else None,
            startup_timeout_s=self._initial.engine.startup_timeout_s,
            move_timeout_s=self._initial.engine.move_timeout_s,
            score_timeout_s=self._initial.engine.score_timeout_s,
        )
        return AppConfig(
            engine=engine,
            difficulty=str(self.difficulty_combo.currentData()),
            board_size=int(self.board_combo.currentData()),
            komi=float(self.komi_spin.value()),
            theme=str(self.theme_combo.currentData()),
        )


def _row_with_button(edit: QLineEdit, button: QPushButton) -> QWidget:
    container = QWidget()
    layout = QVBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(edit)
    layout.addWidget(button)
    return container


class ConfirmDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        title: str = "确认",
        message: str = "",
        confirm_text: str = "确认",
        cancel_text: str = "取消",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        layout = QVBoxLayout(self)
        self.message_label = QLabel(message)
        self.message_label.setWordWrap(True)
        layout.addWidget(self.message_label)

        self.ok_button = QPushButton(confirm_text)
        self.cancel_button = QPushButton(cancel_text)
        self.ok_button.setAutoDefault(True)
        self.cancel_button.setAutoDefault(False)
        self.ok_button.setDefault(True)
        layout.addWidget(self.ok_button)
        layout.addWidget(self.cancel_button)
        self.ok_button.clicked.connect(self.accept)
        self.cancel_button.clicked.connect(self.reject)
        self.ok_button.setFocus()

    def keyPressEvent(self, event: object) -> None:
        key = getattr(event, "key", lambda: None)()
        if key == Qt.Key.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)  # type: ignore[arg-type]


class DeadStoneDialog(QDialog):
    """Let the user mark whole stone chains as dead after both players pass."""

    def __init__(
        self,
        state: GameState,
        initial_dead: frozenset[Point] = frozenset(),
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("调整死子")
        self.setModal(True)
        self._state = state
        self._checks: list[tuple[QCheckBox, frozenset[Point]]] = []
        layout = QVBoxLayout(self)
        hint = QLabel(
            "勾选判定为死子的棋块；取消勾选则视为活棋。确认后将按数子法重新计算胜负。"
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        for color, points in list_stone_groups(state.board):
            ordered = sorted(points, key=lambda p: (p.row, p.col))
            rep = ordered[0]
            color_name = "黑方" if color is Player.BLACK else "白方"
            coord = f"{chr(ord('A') + rep.col)}{state.board.size - rep.row}"
            checkbox = QCheckBox(f"{color_name} {len(points)} 子（{coord} 起）")
            checkbox.setChecked(bool(points & initial_dead))
            self._checks.append((checkbox, points))
            layout.addWidget(checkbox)
        if not self._checks:
            layout.addWidget(QLabel("棋盘上没有可标记的棋块。"))
        layout.addWidget(_make_button_box(self, "重新计分"))

    def selected_dead_stones(self) -> frozenset[Point]:
        dead: set[Point] = set()
        for checkbox, points in self._checks:
            if checkbox.isChecked():
                dead.update(points)
        return frozenset(dead)


class GameOverDialog(QDialog):
    def __init__(
        self,
        result: GameResult | None,
        *,
        failed: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("对局结束")
        self.setModal(True)
        self.retry_requested = False
        self.dead_adjust_requested = False
        layout = QVBoxLayout(self)
        if failed or result is None:
            text = "终局结果计算失败。"
        else:
            winner_name = "黑方" if result.winner is Player.BLACK else "白方"
            if result.reason == "resign":
                text = f"{winner_name}中盘胜（对方认输）。"
            else:
                text = f"{winner_name}胜 {result.margin:g} 目。"
        self.result_label = QLabel(text)
        self.result_label.setWordWrap(True)
        layout.addWidget(self.result_label)

        self.button_row = QWidget()
        from PySide6.QtWidgets import QHBoxLayout

        row = QHBoxLayout(self.button_row)
        row.setContentsMargins(0, 0, 0, 0)
        self.retry_button: QPushButton | None = None
        if failed:
            self.retry_button = QPushButton("重试计分")
            self.retry_button.setAutoDefault(False)
            self.retry_button.clicked.connect(self._on_retry)
            row.addWidget(self.retry_button)
        self.dead_button: QPushButton | None = None
        if not failed and result is not None and result.reason != "resign":
            self.dead_button = QPushButton("调整死子")
            self.dead_button.setAutoDefault(False)
            self.dead_button.clicked.connect(self._on_adjust_dead)
            row.addWidget(self.dead_button)
        self.close_button = QPushButton("关闭")
        self.close_button.setDefault(True)
        self.close_button.setAutoDefault(True)
        self.close_button.clicked.connect(self.accept)
        row.addWidget(self.close_button)
        layout.addWidget(self.button_row)

    def _on_retry(self) -> None:
        self.retry_requested = True
        self.accept()

    def _on_adjust_dead(self) -> None:
        self.dead_adjust_requested = True
        self.accept()
