from __future__ import annotations

import logging
import queue
import sys
import threading
from collections.abc import Callable
from typing import TypeVar

from keyboard_go.application.config import AppConfig, default_app_data_dir
from keyboard_go.application.game_controller import GameController
from keyboard_go.application.game_session import GameSession
from keyboard_go.infrastructure.kata_engine import KataGoEngine
from keyboard_go.infrastructure.logging_setup import setup_logging
from keyboard_go.infrastructure.persistence import ConfigStore, GameRepositoryImpl
from keyboard_go.presentation.main_window import MainWindow, QtDispatcher

T = TypeVar("T")


class BackgroundTaskRunner:
    """Single daemon worker so AI requests never block the Qt main thread."""

    def __init__(self) -> None:
        self._queue: queue.Queue[
            tuple[
                Callable[[], object],
                Callable[[object], None],
                Callable[[BaseException], None],
            ]
            | None
        ] = queue.Queue()
        self._thread = threading.Thread(
            target=self._run, name="keyboard-go-engine", daemon=True
        )
        self._thread.start()

    def submit(
        self,
        task: Callable[[], T],
        on_success: Callable[[T], None],
        on_error: Callable[[BaseException], None],
    ) -> None:
        self._queue.put((task, on_success, on_error))  # type: ignore[arg-type]

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                return
            task, on_success, on_error = item
            try:
                result = task()
            except BaseException as exc:  # noqa: BLE001
                on_error(exc)
            else:
                on_success(result)

    def shutdown(self) -> None:
        self._queue.put(None)


def build_application() -> tuple[MainWindow, GameController, BackgroundTaskRunner]:
    from PySide6.QtWidgets import QApplication

    setup_logging(default_app_data_dir() / "logs")
    logger = logging.getLogger(__name__)
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    if not isinstance(app, QApplication):
        raise RuntimeError("QApplication instance is not compatible")
    app.setApplicationName("KeyboardGo")
    app.setApplicationDisplayName("键盘围棋 Keyboard Go")

    config_store = ConfigStore(default_app_data_dir() / "config.json")
    app_config = config_store.load()
    dispatcher = QtDispatcher()
    engine = KataGoEngine(app_config.engine)
    session = GameSession(app_config.game_config())
    task_runner = BackgroundTaskRunner()
    repository = GameRepositoryImpl()
    controller = GameController(
        session=session,
        engine=engine,
        task_runner=task_runner,
        dispatcher=dispatcher,
        repository=repository,
    )

    def on_config_changed(config: object) -> None:
        if isinstance(config, AppConfig):
            logger.info("应用设置已更新，补齐棋盘尺寸/难度将在下一局生效")
            engine.update_config(config.engine)

    window = MainWindow(
        controller=controller,
        app_config=app_config,
        config_store=config_store,
        on_config_changed=on_config_changed,
    )
    controller.new_game(app_config.game_config())
    window.board.setFocus()
    return window, controller, task_runner


def main() -> int:
    window, controller, task_runner = build_application()
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if not isinstance(app, QApplication):
        raise RuntimeError("QApplication not initialized")
    window.show()
    window.maybe_show_onboarding()
    window.board.setFocus()
    try:
        return app.exec()
    finally:
        controller.shutdown()
        task_runner.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
