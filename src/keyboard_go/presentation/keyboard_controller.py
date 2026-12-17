from __future__ import annotations

from enum import Enum

from PySide6.QtCore import QObject, Qt, QTimer, Signal


class InputContext(Enum):
    BOARD = "board"
    MENU = "menu"
    DIALOG = "dialog"


class BoardAction(Enum):
    MOVE_UP = "move_up"
    MOVE_DOWN = "move_down"
    MOVE_LEFT = "move_left"
    MOVE_RIGHT = "move_right"
    CONFIRM = "confirm"
    PASS = "pass"
    RESIGN = "resign"
    UNDO = "undo"
    MENU = "menu"
    CANCEL = "cancel"
    NEW_GAME = "new_game"
    SAVE_GAME = "save_game"
    OPEN_GAME = "open_game"
    SWITCH_FOCUS = "switch_focus"


ARROW_ACTIONS = frozenset(
    {
        BoardAction.MOVE_UP,
        BoardAction.MOVE_DOWN,
        BoardAction.MOVE_LEFT,
        BoardAction.MOVE_RIGHT,
    }
)

_CTRL_KEYS: dict[int, BoardAction] = {
    int(Qt.Key.Key_Z): BoardAction.UNDO,
    int(Qt.Key.Key_N): BoardAction.NEW_GAME,
    int(Qt.Key.Key_S): BoardAction.SAVE_GAME,
    int(Qt.Key.Key_O): BoardAction.OPEN_GAME,
}

_PLAIN_KEYS: dict[int, BoardAction] = {
    int(Qt.Key.Key_Up): BoardAction.MOVE_UP,
    int(Qt.Key.Key_Down): BoardAction.MOVE_DOWN,
    int(Qt.Key.Key_Left): BoardAction.MOVE_LEFT,
    int(Qt.Key.Key_Right): BoardAction.MOVE_RIGHT,
    int(Qt.Key.Key_Return): BoardAction.CONFIRM,
    int(Qt.Key.Key_Enter): BoardAction.CONFIRM,
    int(Qt.Key.Key_Space): BoardAction.MENU,
    int(Qt.Key.Key_Escape): BoardAction.CANCEL,
    int(Qt.Key.Key_Tab): BoardAction.SWITCH_FOCUS,
    int(Qt.Key.Key_P): BoardAction.PASS,
    int(Qt.Key.Key_R): BoardAction.RESIGN,
}

_ARROW_KEYS = frozenset(
    {
        int(Qt.Key.Key_Up),
        int(Qt.Key.Key_Down),
        int(Qt.Key.Key_Left),
        int(Qt.Key.Key_Right),
    }
)


def map_key(key: int, modifiers: Qt.KeyboardModifier) -> BoardAction | None:
    ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
    alt = bool(modifiers & Qt.KeyboardModifier.AltModifier)
    if alt:
        return None
    if ctrl:
        return _CTRL_KEYS.get(key)
    return _PLAIN_KEYS.get(key)


class KeyboardController(QObject):
    action_requested = Signal(object)

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        repeat_delay_ms: int = 300,
        repeat_interval_ms: int = 80,
    ) -> None:
        super().__init__(parent)
        self._repeat_delay_ms = repeat_delay_ms
        self._repeat_interval_ms = repeat_interval_ms
        self._repeat_action: BoardAction | None = None
        self._delay_timer = QTimer(self)
        self._delay_timer.setSingleShot(True)
        self._delay_timer.timeout.connect(self._on_delay_timeout)
        self._interval_timer = QTimer(self)
        self._interval_timer.setInterval(repeat_interval_ms)
        self._interval_timer.timeout.connect(self._on_interval_timeout)
        self.last_context = InputContext.BOARD

    @property
    def is_repeating(self) -> bool:
        return self._repeat_action is not None

    @property
    def repeat_action(self) -> BoardAction | None:
        return self._repeat_action

    def handle_key(
        self,
        key: int,
        modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier,
        *,
        auto_repeat: bool = False,
        context: InputContext = InputContext.BOARD,
    ) -> BoardAction | None:
        self.last_context = context
        if context is not InputContext.BOARD:
            self.stop_repeat()
            return None
        if auto_repeat:
            return None
        action = map_key(key, modifiers)
        if action is None:
            self.stop_repeat()
            return None
        if action in ARROW_ACTIONS:
            self._start_repeat(action)
        else:
            self.stop_repeat()
        self.action_requested.emit(action)
        return action

    def _start_repeat(self, action: BoardAction) -> None:
        self.stop_repeat()
        self._repeat_action = action
        self._delay_timer.start(self._repeat_delay_ms)

    def _on_delay_timeout(self) -> None:
        if self._repeat_action is None:
            return
        self._emit_repeat()
        self._interval_timer.start(self._repeat_interval_ms)

    def _on_interval_timeout(self) -> None:
        self._emit_repeat()

    def _emit_repeat(self) -> None:
        if self._repeat_action is not None:
            self.action_requested.emit(self._repeat_action)

    def stop_repeat(self) -> None:
        self._delay_timer.stop()
        self._interval_timer.stop()
        self._repeat_action = None

    def release_key(self, key: int) -> None:
        if key in _ARROW_KEYS:
            self.stop_repeat()
