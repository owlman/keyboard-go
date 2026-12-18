"""应用配置模型与存储接口。

配置属于应用层契约：Presentation 与 Infrastructure 都依赖它，
而不是让 Presentation 反向依赖 Infrastructure 的持久化实现。
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from keyboard_go.application.game_session import GameConfig
from keyboard_go.domain.board import Player
from keyboard_go.domain.game_state import KoRule


@dataclass(frozen=True, slots=True)
class EngineConfig:
    executable: Path
    model_path: Path
    config_path: Path | None = None
    startup_timeout_s: float = 10.0
    move_timeout_s: float = 30.0
    score_timeout_s: float = 30.0


@dataclass(frozen=True, slots=True)
class AppConfig:
    engine: EngineConfig
    difficulty: str = "normal"
    board_size: int = 9
    komi: float = 7.5
    theme: str = "classic"
    onboarding_completed: bool = False

    def game_config(self, ko_rule: KoRule = KoRule.POSITIONAL_SUPERKO) -> GameConfig:
        return GameConfig(
            board_size=self.board_size,
            komi=self.komi,
            difficulty=self.difficulty,
            ko_rule=ko_rule,
            human_color=Player.BLACK,
        )


class AppConfigStore(Protocol):
    """配置持久化的应用层端口（Infrastructure 的 ConfigStore 实现）。"""

    def load(self) -> AppConfig: ...

    def save(self, config: AppConfig) -> None: ...


def default_app_data_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "KeyboardGo"
    return Path.home() / ".config" / "KeyboardGo"


def resolve_engine_executable(executable: Path) -> Path | None:
    """Resolve a configured KataGo executable, including bare names on PATH."""
    if executable.is_file():
        return executable
    if not executable.is_absolute() and executable.parent == Path("."):
        found = shutil.which(str(executable))
        if found:
            return Path(found)
    return None


def missing_engine_files(config: EngineConfig) -> list[str]:
    """Return human-readable descriptions of missing KataGo files."""
    missing: list[str] = []
    if resolve_engine_executable(config.executable) is None:
        missing.append(f"KataGo 可执行文件：{config.executable}")
    if not config.model_path.is_file():
        missing.append(f"KataGo 模型文件：{config.model_path}")
    if config.config_path is not None and not config.config_path.is_file():
        missing.append(f"KataGo 配置文件：{config.config_path}")
    return missing


def default_app_config() -> AppConfig:
    exe_env = os.environ.get("KATAGO_EXE")
    model_env = os.environ.get("KATAGO_MODEL")
    cfg_env = os.environ.get("KATAGO_CONFIG")
    executable = Path(exe_env) if exe_env else Path("katago")
    model_path = Path(model_env) if model_env else Path("model.bin.gz")
    config_path = Path(cfg_env) if cfg_env else None
    return AppConfig(
        engine=EngineConfig(
            executable=executable, model_path=model_path, config_path=config_path
        )
    )
