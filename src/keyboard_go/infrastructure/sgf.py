"""Minimal SGF FF[4] reader/writer for keyboard-go snapshots.

Supported subset: a single game tree, root metadata (GM/FF/SZ/KM/RU/RE),
and sequential B/W move properties with coordinates or empty pass values.
Variations, setup stones and unsupported board sizes/rules are rejected with
readable ``ValueError`` messages.
"""

from __future__ import annotations

from dataclasses import dataclass

from keyboard_go.application.game_session import (
    Actor,
    GameConfig,
    GamePhase,
    GameSession,
    GameSnapshot,
    MoveRecord,
)
from keyboard_go.domain.board import Player, Point
from keyboard_go.domain.game_state import KoRule, Move
from keyboard_go.domain.scoring import AreaScorer

_SUPPORTED_SIZES = (9, 13, 19)
_SETUP_PROPERTIES = {"AB", "AW", "AE"}
_META_PROPERTIES = {"GM", "FF", "CA", "AP", "SZ", "KM", "RU", "RE", "PB", "PW"}


@dataclass(frozen=True, slots=True)
class _ParsedSgf:
    size: int
    komi: float | None
    result: str | None
    moves: tuple[tuple[Player, Point | None], ...]


def snapshot_to_sgf(snapshot: GameSnapshot) -> str:
    config = snapshot.config
    if config.board_size not in _SUPPORTED_SIZES:
        raise ValueError(f"SGF 仅支持 9/13/19 路棋盘，当前为 {config.board_size}")
    props = [
        "GM[1]",
        "FF[4]",
        "CA[UTF-8]",
        "AP[keyboard-go:1.0]",
        f"SZ[{config.board_size}]",
        f"KM[{config.komi:g}]",
        "RU[Chinese]",
    ]
    result = _result_text(snapshot)
    if result is not None:
        props.append(f"RE[{result}]")
    parts = ["(;", " ".join(props)]
    for record in snapshot.moves:
        move = record.move
        color = "B" if move.player is Player.BLACK else "W"
        if move.point is None:
            parts.append(f";{color}[]")
        else:
            parts.append(f";{color}[{_point_to_sgf(move.point)}]")
    parts.append(")")
    return "".join(parts) + "\n"


def snapshot_from_sgf(text: str, config: GameConfig) -> GameSnapshot:
    parsed = _parse_sgf(text)
    effective_komi = parsed.komi if parsed.komi is not None else config.komi
    effective_config = GameConfig(
        board_size=parsed.size,
        komi=effective_komi,
        difficulty=config.difficulty,
        ko_rule=config.ko_rule or KoRule.POSITIONAL_SUPERKO,
        human_color=Player.BLACK,
    )
    records: list[MoveRecord] = []
    for color, point in parsed.moves:
        actor = Actor.HUMAN if color is Player.BLACK else Actor.AI
        records.append(MoveRecord(actor=actor, move=Move(player=color, point=point)))

    resign_loser: Player | None = None
    if parsed.result is not None:
        winner, is_resign = _parse_result(parsed.result)
        if winner is not None and is_resign:
            resign_loser = winner.opponent

    snapshot = GameSnapshot(
        schema_version=1,
        config=effective_config,
        moves=tuple(records),
        resign_loser=resign_loser,
    )
    # Validate by replaying (also handles result-only terminal SGFs below).
    try:
        session = GameSession.from_snapshot(snapshot, require_stable=False)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"无法重放 SGF 对局：{exc}") from exc

    if (
        parsed.result is not None
        and resign_loser is None
        and session.phase is not GamePhase.GAME_OVER
    ):
        # A scored/resigned SGF may omit the final pass pair. Append passes until
        # the game is in a finished state so the UI can score it locally.
        extra = list(records)
        while session.phase is not GamePhase.GAME_OVER:
            if session.phase is GamePhase.HUMAN_TURN:
                actor = Actor.HUMAN
                color = Player.BLACK
            elif session.phase is GamePhase.AI_THINKING:
                actor = Actor.AI
                color = Player.WHITE
            else:
                break
            extra.append(
                MoveRecord(actor=actor, move=Move(player=color, point=None))
            )
            snapshot = GameSnapshot(
                schema_version=1,
                config=effective_config,
                moves=tuple(extra),
                resign_loser=None,
            )
            try:
                session = GameSession.from_snapshot(
                    snapshot, require_stable=False
                )
            except Exception as exc:  # noqa: BLE001
                raise ValueError(f"无法补全终局状态：{exc}") from exc
        records = extra
        snapshot = GameSnapshot(
            schema_version=1,
            config=effective_config,
            moves=tuple(records),
            resign_loser=None,
        )
    # Final validation and stable-phase requirement are handled by from_snapshot.
    try:
        GameSession.from_snapshot(snapshot)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"无法重放 SGF 对局：{exc}") from exc
    return snapshot


def _result_text(snapshot: GameSnapshot) -> str | None:
    try:
        session = GameSession.from_snapshot(snapshot)
    except Exception:  # noqa: BLE001
        session = None
    result = session.state.result if session is not None and session.has_state else None
    if result is not None:
        if result.reason == "resign":
            return "B+R" if result.winner is Player.BLACK else "W+R"
        margin = f"{result.margin:g}"
        return f"B+{margin}" if result.winner is Player.BLACK else f"W+{margin}"
    if snapshot.resign_loser is not None:
        return "B+R" if snapshot.resign_loser is Player.WHITE else "W+R"
    if session is not None and session.phase is GamePhase.GAME_OVER:
        state = session.state
        if not state.is_finished:
            return None
        summary = AreaScorer.score(state, AreaScorer.suggest_dead_stones(state))
        margin = f"{summary.margin:g}"
        return f"B+{margin}" if summary.winner is Player.BLACK else f"W+{margin}"
    return None


def _parse_result(raw: str) -> tuple[Player | None, bool]:
    value = raw.strip()
    if value in ("", "0", "Draw", "draw"):
        return None, False
    upper = value.upper()
    if upper.startswith("B+"):
        winner = Player.BLACK
    elif upper.startswith("W+"):
        winner = Player.WHITE
    else:
        raise ValueError(f"不支持的 SGF 结果：{raw}")
    suffix = value[2:].strip()
    if not suffix:
        raise ValueError(f"不完整的 SGF 结果：{raw}")
    is_resign = suffix.upper() in ("R", "RESIGN")
    if not is_resign:
        try:
            float(suffix)
        except ValueError as exc:
            raise ValueError(f"不支持的 SGF 结果格式：{raw}") from exc
    return winner, is_resign


def _point_to_sgf(point: Point) -> str:
    return chr(ord("a") + point.col) + chr(ord("a") + point.row)


def _from_sgf_point(raw: str, size: int) -> Point | None:
    value = raw.strip()
    if value == "":
        return None
    if len(value) != 2:
        raise ValueError(f"无效的 SGF 坐标：{raw!r}")
    col = ord(value[0]) - ord("a")
    row = ord(value[1]) - ord("a")
    if not (0 <= row < size and 0 <= col < size):
        raise ValueError(f"SGF 坐标超出棋盘范围：{raw!r}")
    return Point(row=row, col=col)


def _parse_sgf(text: str) -> _ParsedSgf:
    source = text.lstrip("\ufeff")
    length = len(source)
    index = 0

    def skip_ws() -> None:
        nonlocal index
        while index < length and source[index].isspace():
            index += 1

    def parse_value() -> str:
        nonlocal index
        if index >= length or source[index] != "[":
            raise ValueError("SGF 属性缺少 '['")
        index += 1
        chars: list[str] = []
        while index < length:
            ch = source[index]
            if ch == "\\":
                index += 1
                if index >= length:
                    raise ValueError("SGF 属性值转义不完整")
                escaped = source[index]
                if escaped == "\r":
                    index += 1
                    if index < length and source[index] == "\n":
                        index += 1
                    continue
                if escaped == "\n":
                    index += 1
                    continue
                chars.append(escaped)
                index += 1
            elif ch == "]":
                index += 1
                return "".join(chars)
            else:
                chars.append(ch)
                index += 1
        raise ValueError("SGF 属性值缺少 ']'")

    def parse_tree() -> tuple[list[tuple[str, list[str]]], bool]:
        nonlocal index
        if index >= length or source[index] != "(":
            raise ValueError("SGF 对局必须从 '(' 开始")
        index += 1
        skip_ws()
        if index >= length or source[index] != ";":
            raise ValueError("SGF 节点缺少 ';'")
        props: list[tuple[str, list[str]]] = []
        while index < length:
            skip_ws()
            if index >= length or source[index] != ";":
                raise ValueError("SGF 节点缺少 ';'")
            index += 1
            while True:
                skip_ws()
                if index >= length:
                    raise ValueError("SGF 对局缺少 ')'")
                ch = source[index]
                if ch in ";)":
                    break
                if ch == "(":
                    raise ValueError("暂不支持 SGF 分支变化（variation）")
                start = index
                while index < length and source[index].isalpha():
                    index += 1
                ident = source[start:index]
                if not ident:
                    raise ValueError(f"SGF 出现意外字符：{source[index]!r}")
                if not ident.isupper():
                    raise ValueError(f"SGF 属性名必须大写：{ident}")
                values: list[str] = []
                skip_ws()
                if index >= length or source[index] != "[":
                    raise ValueError(f"SGF 属性 {ident} 缺少 '['")
                while index < length and source[index] == "[":
                    values.append(parse_value())
                    skip_ws()
                props.append((ident, values))
            if source[index] == ";":
                continue
            if source[index] == ")":
                index += 1
                return props, False
            if source[index] == "(":
                raise ValueError("暂不支持 SGF 分支变化（variation）")
        raise ValueError("SGF 对局缺少 ')'")

    skip_ws()
    if index >= length or source[index] != "(":
        raise ValueError("SGF 内容为空或缺少 '('")
    props, _ = parse_tree()
    skip_ws()
    if index < length:
        raise ValueError("暂不支持多个 SGF 对局或尾部多余内容")

    size: int | None = None
    komi: float | None = None
    result: str | None = None
    raw_moves: list[tuple[Player, str]] = []
    for ident, values in props:
        if ident in _SETUP_PROPERTIES:
            raise ValueError("不支持含摆子/让子属性（AB/AW/AE）的 SGF")
        if ident == "GM":
            if not values or values[0].strip() != "1":
                raise ValueError("仅支持围棋 SGF（GM[1]）")
        elif ident == "FF":
            if not values or values[0].strip() not in ("3", "4"):
                raise ValueError("仅支持 SGF FF[3] 或 FF[4]")
        elif ident == "SZ":
            if len(values) != 1:
                raise ValueError("SGF SZ 属性不合法")
            raw_size = values[0].strip()
            if ":" in raw_size:
                left, right = raw_size.split(":", 1)
                if left != right:
                    raise ValueError("不支持非正方形棋盘 SGF")
                raw_size = left
            try:
                parsed_size = int(raw_size)
            except ValueError as exc:
                raise ValueError(f"无效的 SGF 棋盘尺寸：{raw_size}") from exc
            if parsed_size not in _SUPPORTED_SIZES:
                raise ValueError(
                    f"SGF 仅支持 9/13/19 路棋盘，当前为 {parsed_size}"
                )
            size = parsed_size
        elif ident == "KM":
            if len(values) != 1:
                raise ValueError("SGF KM 属性不合法")
            try:
                komi = float(values[0].strip())
            except ValueError as exc:
                raise ValueError(f"无效的 SGF 贴目：{values[0]}") from exc
        elif ident == "RU":
            if len(values) != 1:
                raise ValueError("SGF RU 属性不合法")
            rule = values[0].strip()
            if rule and rule.lower() not in (
                "chinese",
                "中国规则",
                "中国",
            ):
                raise ValueError(f"仅支持中国规则 SGF，当前为 {rule}")
        elif ident == "RE":
            if len(values) != 1:
                raise ValueError("SGF RE 属性不合法")
            result = values[0]
        elif ident in ("B", "W"):
            if len(values) != 1:
                raise ValueError(f"SGF {ident} 属性必须有且只有一个坐标")
            color = Player.BLACK if ident == "B" else Player.WHITE
            if not raw_moves and color is not Player.BLACK:
                raise ValueError("SGF 对局必须由黑方先行")
            expected = (
                Player.BLACK if len(raw_moves) % 2 == 0 else Player.WHITE
            )
            if color is not expected:
                raise ValueError("SGF 落子颜色顺序不符合黑白交替")
            raw_moves.append((color, values[0]))
        elif ident in _META_PROPERTIES:
            continue
        else:
            # Tolerated informational properties in FF[4] files.
            continue

    if size is None:
        raise ValueError("SGF 缺少棋盘尺寸 SZ")
    if not raw_moves and result is None:
        raise ValueError("SGF 对局没有落子记录")
    if result is not None:
        _parse_result(result)
    if not raw_moves:
        # Empty game snapshot is valid for an empty active game only; reject
        # empty files that claim a result because they cannot be replayed.
        raise ValueError("SGF 对局没有落子记录")
    moves = tuple(
        (color, _from_sgf_point(raw, size)) for color, raw in raw_moves
    )
    return _ParsedSgf(size=size, komi=komi, result=result, moves=moves)
