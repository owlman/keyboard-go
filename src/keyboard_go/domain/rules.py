from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from keyboard_go.domain.board import Board, Player, Point
from keyboard_go.domain.game_state import (
    GameResult,
    GameState,
    GameStatus,
    KoRule,
    Move,
)


class IllegalMoveReason(Enum):
    OUT_OF_BOUNDS = "out_of_bounds"
    OCCUPIED = "occupied"
    SUICIDE = "suicide"
    KO = "ko"
    SUPERKO = "superko"
    GAME_OVER = "game_over"
    WRONG_TURN = "wrong_turn"


class IllegalMoveError(Exception):
    def __init__(self, reason: IllegalMoveReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class LegalityResult:
    legal: bool
    reason: IllegalMoveReason | None = None


def group_and_liberties(
    board: Board, point: Point
) -> tuple[frozenset[Point], frozenset[Point]]:
    if not point.is_on_board(board.size):
        raise ValueError(f"point {point} is outside board of size {board.size}")
    color = board.get(point)
    if color is None:
        return frozenset(), frozenset()

    stones: set[Point] = {point}
    liberties: set[Point] = set()
    stack = [point]
    while stack:
        current = stack.pop()
        for neighbor in board.neighbors(current):
            cell = board.get(neighbor)
            if cell is None:
                liberties.add(neighbor)
            elif cell is color and neighbor not in stones:
                stones.add(neighbor)
                stack.append(neighbor)
    return frozenset(stones), frozenset(liberties)


def count_liberties(board: Board, point: Point) -> int:
    _, liberties = group_and_liberties(board, point)
    return len(liberties)


@dataclass(frozen=True, slots=True)
class _Evaluation:
    board: Board
    captured: int
    reason: IllegalMoveReason | None


def _evaluate_move(state: GameState, move: Move) -> _Evaluation:
    if state.status is not GameStatus.ACTIVE:
        return _Evaluation(state.board, 0, IllegalMoveReason.GAME_OVER)
    if move.player is not state.current_player:
        return _Evaluation(state.board, 0, IllegalMoveReason.WRONG_TURN)
    point = move.point
    if point is None:
        raise ValueError("_evaluate_move requires a point move")
    if not point.is_on_board(state.board.size):
        return _Evaluation(state.board, 0, IllegalMoveReason.OUT_OF_BOUNDS)
    if state.board.get(point) is not None:
        return _Evaluation(state.board, 0, IllegalMoveReason.OCCUPIED)

    board = state.board.place(point, move.player)
    opponent = move.player.opponent
    captured_points: set[Point] = set()
    visited: set[Point] = {point}
    for neighbor in board.neighbors(point):
        if board.get(neighbor) is not opponent or neighbor in visited:
            continue
        group, liberties = group_and_liberties(board, neighbor)
        visited.update(group)
        if not liberties:
            captured_points.update(group)

    if captured_points:
        board = board.remove(captured_points)

    # Suicide check after captures have been removed.
    _, own_liberties = group_and_liberties(board, point)
    if not own_liberties:
        return _Evaluation(state.board, 0, IllegalMoveReason.SUICIDE)

    new_position = board.canonical_bytes()
    if state.rules.ko_rule is KoRule.SIMPLE:
        if (
            state.last_move is not None
            and state.last_move.point is not None
            and state.previous_position is not None
            and new_position == state.previous_position
        ):
            return _Evaluation(state.board, 0, IllegalMoveReason.KO)
    else:
        if new_position in state.position_history:
            return _Evaluation(state.board, 0, IllegalMoveReason.SUPERKO)

    return _Evaluation(board, len(captured_points), None)


def check_legality(state: GameState, move: Move) -> LegalityResult:
    evaluation = _evaluate_move(state, move)
    return LegalityResult(legal=evaluation.reason is None, reason=evaluation.reason)


def apply_move(state: GameState, move: Move) -> GameState:
    evaluation = _evaluate_move(state, move)
    if evaluation.reason is not None:
        raise IllegalMoveError(evaluation.reason)
    if move.point is None:
        raise ValueError("move point is required")

    captures = list(state.captures)
    if evaluation.captured:
        if move.player is Player.BLACK:
            captures[0] += evaluation.captured
        else:
            captures[1] += evaluation.captured
    new_position = evaluation.board.canonical_bytes()
    return GameState(
        board=evaluation.board,
        current_player=move.player.opponent,
        captures=(captures[0], captures[1]),
        last_move=move,
        consecutive_passes=0,
        move_number=state.move_number + 1,
        position_history=state.position_history | {new_position},
        rules=state.rules,
        status=GameStatus.ACTIVE,
        result=None,
        previous_position=state.board.canonical_bytes(),
    )


def apply_pass(state: GameState) -> GameState:
    if state.status is not GameStatus.ACTIVE:
        raise IllegalMoveError(IllegalMoveReason.GAME_OVER)
    player = state.current_player
    passes = state.consecutive_passes + 1
    status = GameStatus.FINISHED if passes >= 2 else GameStatus.ACTIVE
    return GameState(
        board=state.board,
        current_player=player.opponent,
        captures=state.captures,
        last_move=Move(player=player, point=None),
        consecutive_passes=passes,
        move_number=state.move_number + 1,
        position_history=state.position_history,
        rules=state.rules,
        status=status,
        result=None,
        previous_position=state.board.canonical_bytes(),
    )


def resign(state: GameState, player: Player) -> GameState:
    if state.status is not GameStatus.ACTIVE:
        raise IllegalMoveError(IllegalMoveReason.GAME_OVER)
    return GameState(
        board=state.board,
        current_player=state.current_player,
        captures=state.captures,
        last_move=state.last_move,
        consecutive_passes=state.consecutive_passes,
        move_number=state.move_number,
        position_history=state.position_history,
        rules=state.rules,
        status=GameStatus.FINISHED,
        result=GameResult(winner=player.opponent, margin=0.0, reason="resign"),
        previous_position=state.previous_position,
    )
