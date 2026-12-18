from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from keyboard_go.application.config import (
    AppConfig,
    EngineConfig,
    default_app_config,
)
from keyboard_go.application.game_session import (
    DEFAULT_DIFFICULTIES,
    Actor,
    GameConfig,
    GameSnapshot,
    MoveRecord,
)
from keyboard_go.domain.board import Player, Point
from keyboard_go.domain.game_state import GameResult, KoRule, Move

logger = logging.getLogger(__name__)


class PersistenceError(Exception):
    pass


def _require_mapping(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{name} 必须是对象")
    return value


def _require_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} 必须是数字")
    return float(value)


def _require_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} 必须是整数")
    return value


def _parse_config(data: Any) -> AppConfig:
    root = _require_mapping(data, "config")
    engine_data = _require_mapping(root.get("engine"), "engine")
    executable = engine_data.get("executable")
    model_path = engine_data.get("model_path")
    if not isinstance(executable, str) or not executable:
        raise ValueError("engine.executable 必须是非空字符串")
    if not isinstance(model_path, str) or not model_path:
        raise ValueError("engine.model_path 必须是非空字符串")
    config_path_raw = engine_data.get("config_path")
    if config_path_raw is not None and not isinstance(config_path_raw, str):
        raise ValueError("engine.config_path 必须是字符串或 null")
    config_path = Path(config_path_raw) if config_path_raw else None
    startup_timeout = _require_number(
        engine_data.get("startup_timeout_s", 10.0), "engine.startup_timeout_s"
    )
    move_timeout = _require_number(
        engine_data.get("move_timeout_s", 30.0), "engine.move_timeout_s"
    )
    score_timeout = _require_number(
        engine_data.get("score_timeout_s", 30.0), "engine.score_timeout_s"
    )
    board_size = _require_int(root.get("board_size", 9), "board_size")
    if board_size not in (9, 13, 19):
        raise ValueError("board_size 必须是 9、13 或 19")
    difficulty = root.get("difficulty", "normal")
    if not isinstance(difficulty, str) or difficulty not in DEFAULT_DIFFICULTIES:
        raise ValueError("difficulty 不合法")
    komi = _require_number(root.get("komi", 7.5), "komi")
    theme = root.get("theme", "classic")
    if not isinstance(theme, str):
        raise ValueError("theme 必须是字符串")
    onboarding_completed = root.get("onboarding_completed", False)
    if not isinstance(onboarding_completed, bool):
        raise ValueError("onboarding_completed 必须是布尔值")
    return AppConfig(
        engine=EngineConfig(
            executable=Path(executable),
            model_path=Path(model_path),
            config_path=config_path,
            startup_timeout_s=startup_timeout,
            move_timeout_s=move_timeout,
            score_timeout_s=score_timeout,
        ),
        difficulty=difficulty,
        board_size=board_size,
        komi=komi,
        theme=theme,
        onboarding_completed=onboarding_completed,
    )


def _config_to_dict(config: AppConfig) -> dict[str, Any]:
    return {
        "engine": {
            "executable": str(config.engine.executable),
            "model_path": str(config.engine.model_path),
            "config_path": (
                str(config.engine.config_path)
                if config.engine.config_path is not None
                else None
            ),
            "startup_timeout_s": config.engine.startup_timeout_s,
            "move_timeout_s": config.engine.move_timeout_s,
            "score_timeout_s": config.engine.score_timeout_s,
        },
        "difficulty": config.difficulty,
        "board_size": config.board_size,
        "komi": config.komi,
        "theme": config.theme,
        "onboarding_completed": config.onboarding_completed,
    }


class ConfigStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> AppConfig:
        if not self._path.exists():
            return default_app_config()
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            return _parse_config(data)
        except Exception as exc:  # noqa: BLE001
            logger.warning("配置文件无法解析，已回退默认配置：%s", exc)
            return default_app_config()

    def save(self, config: AppConfig) -> None:
        _atomic_write_json(self._path, _config_to_dict(config))


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    temp_path = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(temp_path, path)
    except OSError as exc:
        try:
            if temp_path.exists():
                temp_path.unlink()
        except OSError:
            pass
        raise PersistenceError(f"写入文件失败：{exc}") from exc


def snapshot_to_dict(snapshot: GameSnapshot) -> dict[str, Any]:
    config = snapshot.config
    return {
        "schema_version": snapshot.schema_version,
        "config": {
            "board_size": config.board_size,
            "komi": config.komi,
            "difficulty": config.difficulty,
            "ko_rule": config.ko_rule.value,
            "human_color": config.human_color.value,
        },
        "moves": [
            {
                "actor": record.actor.value,
                "color": record.move.player.value,
                "point": (
                    [record.move.point.row, record.move.point.col]
                    if record.move.point is not None
                    else None
                ),
            }
            for record in snapshot.moves
        ],
        "resign_loser": (
            snapshot.resign_loser.value if snapshot.resign_loser is not None else None
        ),
        "dead_stones": sorted(
            [point.row, point.col] for point in snapshot.dead_stones
        ),
        "result": (
            None
            if snapshot.result is None
            else {
                "winner": snapshot.result.winner.value,
                "margin": snapshot.result.margin,
                "reason": snapshot.result.reason,
                "black_score": snapshot.result.black_score,
                "white_score": snapshot.result.white_score,
            }
        ),
    }


def snapshot_from_dict(data: Any) -> GameSnapshot:
    root = _require_mapping(data, "snapshot")
    schema_version = _require_int(root.get("schema_version"), "schema_version")
    if schema_version != 1:
        raise ValueError(f"不支持的 schema_version：{schema_version}")
    config_data = _require_mapping(root.get("config"), "config")
    board_size = _require_int(config_data.get("board_size"), "board_size")
    if not 2 <= board_size <= 25:
        raise ValueError("board_size 超出范围")
    komi = _require_number(config_data.get("komi"), "komi")
    difficulty = config_data.get("difficulty")
    if not isinstance(difficulty, str) or difficulty not in DEFAULT_DIFFICULTIES:
        raise ValueError("difficulty 不合法")
    ko_raw = config_data.get("ko_rule")
    if ko_raw not in (KoRule.SIMPLE.value, KoRule.POSITIONAL_SUPERKO.value):
        raise ValueError("ko_rule 不合法")
    ko_rule = KoRule(ko_raw)
    human_raw = config_data.get("human_color")
    if human_raw not in (Player.BLACK.value, Player.WHITE.value):
        raise ValueError("human_color 不合法")
    human_color = Player(human_raw)
    config = GameConfig(
        board_size=board_size,
        komi=komi,
        difficulty=difficulty,
        ko_rule=ko_rule,
        human_color=human_color,
    )

    moves_raw = root.get("moves")
    if not isinstance(moves_raw, list):
        raise ValueError("moves 必须是数组")
    records: list[MoveRecord] = []
    for index, item in enumerate(moves_raw):
        move_data = _require_mapping(item, f"moves[{index}]")
        actor_raw = move_data.get("actor")
        if actor_raw not in (Actor.HUMAN.value, Actor.AI.value):
            raise ValueError(f"moves[{index}].actor 不合法")
        color_raw = move_data.get("color")
        if color_raw not in (Player.BLACK.value, Player.WHITE.value):
            raise ValueError(f"moves[{index}].color 不合法")
        actor = Actor(actor_raw)
        color = Player(color_raw)
        point_raw = move_data.get("point")
        point: Point | None
        if point_raw is None:
            point = None
        elif isinstance(point_raw, list) and len(point_raw) == 2:
            row = _require_int(point_raw[0], f"moves[{index}].point[0]")
            col = _require_int(point_raw[1], f"moves[{index}].point[1]")
            if not (0 <= row < board_size and 0 <= col < board_size):
                raise ValueError(f"moves[{index}].point 超出棋盘范围")
            point = Point(row, col)
        else:
            raise ValueError(f"moves[{index}].point 必须是 null 或 [row, col]")
        records.append(MoveRecord(actor=actor, move=Move(player=color, point=point)))

    resign_raw = root.get("resign_loser")
    if resign_raw is None:
        resign_loser = None
    elif resign_raw in (Player.BLACK.value, Player.WHITE.value):
        resign_loser = Player(resign_raw)
    else:
        raise ValueError("resign_loser 不合法")

    dead_raw = root.get("dead_stones", [])
    if not isinstance(dead_raw, list):
        raise ValueError("dead_stones 必须是数组")
    dead_stones: set[Point] = set()
    for index, item in enumerate(dead_raw):
        if not isinstance(item, list) or len(item) != 2:
            raise ValueError(f"dead_stones[{index}] 必须是 [row, col]")
        row = _require_int(item[0], f"dead_stones[{index}][0]")
        col = _require_int(item[1], f"dead_stones[{index}][1]")
        if not (0 <= row < board_size and 0 <= col < board_size):
            raise ValueError(f"dead_stones[{index}] 超出棋盘范围")
        dead_stones.add(Point(row, col))

    result_raw = root.get("result")
    result: GameResult | None = None
    if result_raw is not None:
        result_data = _require_mapping(result_raw, "result")
        winner_raw = result_data.get("winner")
        if winner_raw not in (Player.BLACK.value, Player.WHITE.value):
            raise ValueError("result.winner 不合法")
        reason = result_data.get("reason")
        if not isinstance(reason, str) or not reason:
            raise ValueError("result.reason 必须是非空字符串")
        margin = _require_number(result_data.get("margin"), "result.margin")
        black_raw = result_data.get("black_score")
        white_raw = result_data.get("white_score")
        black_score = (
            _require_number(black_raw, "result.black_score")
            if black_raw is not None
            else None
        )
        white_score = (
            _require_number(white_raw, "result.white_score")
            if white_raw is not None
            else None
        )
        result = GameResult(
            winner=Player(winner_raw),
            margin=margin,
            reason=reason,
            black_score=black_score,
            white_score=white_score,
        )

    return GameSnapshot(
        schema_version=schema_version,
        config=config,
        moves=tuple(records),
        resign_loser=resign_loser,
        dead_stones=frozenset(dead_stones),
        result=result,
    )


class GameRepositoryImpl:
    def save(self, path: Path, snapshot: GameSnapshot) -> None:
        try:
            payload = snapshot_to_dict(snapshot)
            _atomic_write_json(path, payload)
        except PersistenceError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise PersistenceError(f"保存对局失败：{exc}") from exc

    def load(self, path: Path) -> GameSnapshot:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return snapshot_from_dict(data)
        except Exception as exc:  # noqa: BLE001
            raise PersistenceError(f"读取存档失败：{exc}") from exc

    def export_sgf(self, path: Path, snapshot: GameSnapshot) -> None:
        from keyboard_go.infrastructure.sgf import snapshot_to_sgf

        try:
            text = snapshot_to_sgf(snapshot)
            path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = path.with_name(path.name + ".tmp")
            temp_path.write_text(text, encoding="utf-8")
            os.replace(temp_path, path)
        except PersistenceError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise PersistenceError(f"导出 SGF 失败：{exc}") from exc

    def import_sgf(self, path: Path, config: GameConfig) -> GameSnapshot:
        from keyboard_go.infrastructure.sgf import snapshot_from_sgf

        try:
            text = path.read_text(encoding="utf-8-sig")
            return snapshot_from_sgf(text, config)
        except Exception as exc:  # noqa: BLE001
            raise PersistenceError(f"导入 SGF 失败：{exc}") from exc
