"""执行 tests/acceptance/independent/ 下的独立规则 JSON 用例。

期望值只能来自 JSON 文件；本运行器只调用被测 API 取得实际结果并比较。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from keyboard_go.domain.board import Board, Player, Point
from keyboard_go.domain.game_state import GameState, GameStatus, KoRule, Move, RuleSet
from keyboard_go.domain.rules import (
    IllegalMoveError,
    IllegalMoveReason,
    apply_move,
    apply_pass,
    count_liberties,
    resign,
)

DATA_DIR = Path(__file__).resolve().parents[2] / "acceptance" / "independent"

ALLOWED_FINAL_KEYS = {
    "board_size",
    "next_player",
    "stones",
    "empty_points_checked",
    "captures",
    "last_move",
    "passes",
    "move_number",
    "status",
    "result",
    "komi",
    "liberties",
}

ALLOWED_TOP_KEYS = {"schema_version", "name", "description", "rule_variants", "cases"}
ALLOWED_CASE_KEYS = {
    "id",
    "description",
    "board_size",
    "komi",
    "stones",
    "setup_moves",
    "to_play",
    "moves",
    "expect",
}
ALLOWED_ERROR_KEYS = {"at_move", "legal", "reason"}
ALLOWED_STEP_EXPECT_KEYS = {"legal", "reason"}


def _load_cases() -> list[Any]:
    files = sorted(DATA_DIR.glob("*.json"))
    assert files, f"no independent rule JSON files found in {DATA_DIR}"
    params: list[Any] = []
    seen_ids: set[str] = set()
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict), path.name
        unknown_top = set(data) - ALLOWED_TOP_KEYS
        assert not unknown_top, f"{path.name}: unknown top-level keys {unknown_top}"
        assert data["schema_version"] == 1, path.name
        assert data["rule_variants"] == ["simple_ko"], path.name
        for case in data["cases"]:
            unknown_case = set(case) - ALLOWED_CASE_KEYS
            assert not unknown_case, f"{path.name}::{case.get('id')}: {unknown_case}"
            case_id = f"{path.name}::{case['id']}"
            assert case_id not in seen_ids, f"duplicate case id {case_id}"
            seen_ids.add(case_id)
            params.append(pytest.param(case, id=case_id))
    return params


CASES = _load_cases()


def _build_state(case: dict[str, Any]) -> GameState:
    size = int(case["board_size"])
    komi = float(case.get("komi", 7.5))
    rows: list[list[Player | None]] = [[None] * size for _ in range(size)]
    for stone in case.get("stones", []):
        row, col = stone["point"]
        assert 0 <= row < size and 0 <= col < size, f"stone out of bounds: {stone}"
        assert rows[row][col] is None, f"duplicate stone at ({row}, {col})"
        rows[row][col] = Player(stone["player"])
    board = Board.from_rows(rows)
    state = GameState(
        board=board,
        current_player=Player(case.get("to_play", "black")),
        captures=(0, 0),
        last_move=None,
        consecutive_passes=0,
        move_number=0,
        position_history=frozenset({board.canonical_bytes()}),
        rules=RuleSet(ko_rule=KoRule.SIMPLE, komi=komi),
        status=GameStatus.ACTIVE,
        result=None,
        previous_position=None,
    )
    for step in case.get("setup_moves", []):
        state = _apply_step(state, step)
    return state


def _apply_step(state: GameState, step: dict[str, Any]) -> GameState:
    if "action" in step:
        if step["action"] == "resign":
            return resign(state, Player(step["player"]))
        raise AssertionError(f"unsupported action: {step['action']}")
    player = Player(step["player"])
    raw_point = step.get("point")
    if raw_point is None:
        if player is not state.current_player:
            raise IllegalMoveError(IllegalMoveReason.WRONG_TURN)
        return apply_pass(state)
    row, col = raw_point
    return apply_move(state, Move(player=player, point=Point(int(row), int(col))))


def _stone_tuples(stones: list[dict[str, Any]]) -> list[tuple[int, int, str]]:
    result: list[tuple[int, int, str]] = []
    for stone in stones:
        row, col = stone["point"]
        result.append((int(row), int(col), str(stone["player"])))
    return sorted(result)


def _state_stones(state: GameState) -> list[tuple[int, int, str]]:
    result: list[tuple[int, int, str]] = []
    for row in range(state.board.size):
        for col in range(state.board.size):
            cell = state.board.grid[row][col]
            if cell is not None:
                result.append((row, col, cell.value))
    return sorted(result)


def _serialize_last_move(state: GameState) -> dict[str, Any] | None:
    last = state.last_move
    if last is None:
        return None
    return {
        "player": last.player.value,
        "point": None if last.point is None else [last.point.row, last.point.col],
    }


def _assert_final(state: GameState, final: dict[str, Any]) -> None:
    unknown = set(final) - ALLOWED_FINAL_KEYS
    assert not unknown, f"unknown final keys: {unknown}"

    if "board_size" in final:
        assert state.board.size == final["board_size"]
    if "next_player" in final:
        assert state.current_player.value == final["next_player"]
    if "stones" in final:
        assert _state_stones(state) == _stone_tuples(final["stones"])
    for raw_point in final.get("empty_points_checked", []):
        row, col = raw_point
        assert state.board.grid[row][col] is None, f"expected empty at {raw_point}"
    if "captures" in final:
        expected_captures = final["captures"]
        assert state.captures == (
            expected_captures["black"],
            expected_captures["white"],
        )
    if "last_move" in final:
        assert _serialize_last_move(state) == final["last_move"]
    if "passes" in final:
        assert state.consecutive_passes == final["passes"]
    if "move_number" in final:
        assert state.move_number == final["move_number"]
    if "status" in final:
        assert state.status.value == final["status"]
    if "result" in final:
        expected_result = final["result"]
        if expected_result is None:
            assert state.result is None
        else:
            assert state.result is not None
            assert state.result.winner.value == expected_result["winner"]
            assert state.result.reason == expected_result["reason"]
    if "komi" in final:
        assert state.rules.komi == pytest.approx(final["komi"])
    for entry in final.get("liberties", []):
        row, col = entry["point"]
        actual = count_liberties(state.board, Point(int(row), int(col)))
        assert actual == entry["count"], f"liberties at {entry['point']}"


@pytest.mark.parametrize("case", CASES)
def test_independent_rule_case(case: dict[str, Any]) -> None:
    state = _build_state(case)
    expect = case["expect"]
    top_error = expect.get("error")
    if top_error is not None:
        unknown = set(top_error) - ALLOWED_ERROR_KEYS
        assert not unknown, f"unknown error keys: {unknown}"
        assert top_error["legal"] is False
    top_error_seen = False

    for index, step in enumerate(case.get("moves", [])):
        step_expect = step.get("expect", {})
        unknown_step = set(step_expect) - ALLOWED_STEP_EXPECT_KEYS
        assert not unknown_step, f"unknown step expect keys: {unknown_step}"
        is_top_error = top_error is not None and top_error["at_move"] == index
        expected_illegal = step_expect.get("legal") is False or is_top_error
        if expected_illegal:
            expected_reason = step_expect.get("reason")
            if expected_reason is None and is_top_error:
                expected_reason = top_error["reason"]
            before = state
            with pytest.raises(IllegalMoveError) as excinfo:
                _apply_step(state, step)
            assert excinfo.value.reason.value == expected_reason
            assert state == before, "illegal move must not change state"
            if is_top_error:
                top_error_seen = True
        else:
            state = _apply_step(state, step)

    if top_error is not None:
        assert top_error_seen, f"expect.error.at_move={top_error['at_move']} was never hit"
    _assert_final(state, expect["final"])
