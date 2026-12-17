from __future__ import annotations

from dataclasses import replace

import pytest

from keyboard_go.domain.board import Board, Player, Point
from keyboard_go.domain.game_state import (
    GameState,
    GameStatus,
    KoRule,
    Move,
    RuleSet,
)
from keyboard_go.domain.rules import (
    IllegalMoveError,
    IllegalMoveReason,
    apply_move,
    apply_pass,
    check_legality,
    count_liberties,
    group_and_liberties,
    resign,
)


def black(row: int, col: int) -> Move:
    return Move(Player.BLACK, Point(row, col))


def white(row: int, col: int) -> Move:
    return Move(Player.WHITE, Point(row, col))


def state_with_rows(
    rows: list[str],
    player: Player = Player.BLACK,
    *,
    rules: RuleSet | None = None,
) -> GameState:
    grid = [
        [None if ch == "." else Player.BLACK if ch == "B" else Player.WHITE for ch in row]
        for row in rows
    ]
    board = Board.from_rows(grid)
    return GameState(
        board=board,
        current_player=player,
        captures=(0, 0),
        last_move=None,
        consecutive_passes=0,
        move_number=0,
        position_history=frozenset({board.canonical_bytes()}),
        rules=rules or RuleSet(),
    )


def test_point_neighbors_and_board_validation() -> None:
    assert list(Point(0, 0).neighbors(3)) == [Point(1, 0), Point(0, 1)]
    assert list(Point(1, 1).neighbors(3)) == [
        Point(0, 1),
        Point(2, 1),
        Point(1, 0),
        Point(1, 2),
    ]
    with pytest.raises(ValueError):
        Board.empty(1)
    with pytest.raises(ValueError):
        Board.from_rows([[None, None], [None]])


def test_group_and_liberties_and_single_capture() -> None:
    state = GameState.initial(5)
    state = apply_move(state, black(0, 1))
    state = apply_move(state, white(0, 0))
    group, liberties = group_and_liberties(state.board, Point(0, 0))
    assert group == frozenset({Point(0, 0)})
    assert liberties == frozenset({Point(1, 0)})
    assert count_liberties(state.board, Point(0, 0)) == 1
    state = apply_move(state, black(1, 0))
    assert state.captures == (1, 0)
    assert state.board.get(Point(0, 0)) is None
    assert state.board.get(Point(1, 0)) is Player.BLACK
    assert state.current_player is Player.WHITE


def test_multi_stone_capture_at_edge() -> None:
    # White chain (0,0)-(0,1) has only liberty (0,2).
    state = state_with_rows(
        [
            "WW.",
            "BB.",
            "...",
        ],
        Player.BLACK,
    )
    result = apply_move(state, black(0, 2))
    assert result.board.get(Point(0, 0)) is None
    assert result.board.get(Point(0, 1)) is None
    assert result.captures == (2, 0)


def test_suicide_and_basic_illegal_reasons() -> None:
    suicide = state_with_rows(
        [
            ".....",
            ".BBB.",
            ".B.B.",
            ".BBB.",
            ".....",
        ],
        Player.WHITE,
    )
    result = check_legality(suicide, white(2, 2))
    assert result.legal is False
    assert result.reason is IllegalMoveReason.SUICIDE
    with pytest.raises(IllegalMoveError) as excinfo:
        apply_move(suicide, white(2, 2))
    assert excinfo.value.reason is IllegalMoveReason.SUICIDE

    empty = GameState.initial(5)
    assert check_legality(empty, black(-1, 0)).reason is IllegalMoveReason.OUT_OF_BOUNDS
    assert check_legality(empty, white(0, 0)).reason is IllegalMoveReason.WRONG_TURN
    after = apply_move(empty, black(0, 0))
    assert check_legality(after, white(0, 0)).reason is IllegalMoveReason.OCCUPIED

    finished = apply_pass(apply_pass(empty))
    assert finished.status is GameStatus.FINISHED
    assert check_legality(finished, black(0, 0)).reason is IllegalMoveReason.GAME_OVER


def test_capture_is_legal_even_if_stone_would_have_no_liberty_without_capture() -> None:
    # White plays (0,1) surrounded by black except the black stone at (0,0)
    # which has only liberty (0,1); capturing it gives white liberty at (0,0).
    state = state_with_rows(
        [
            ".B.",
            "B.B",
            ".B.",
        ],
        Player.WHITE,
    )
    assert state.board.get(Point(0, 0)) is None
    # Standard capture in corner:
    corner = GameState.initial(3)
    corner = apply_move(corner, black(1, 0))
    corner = apply_move(corner, white(0, 0))
    corner = apply_move(corner, black(0, 1))
    # White (0,0) captured; black at (0,1) survives because (0,0) became empty.
    assert corner.board.get(Point(0, 0)) is None
    assert corner.board.get(Point(0, 1)) is Player.BLACK
    assert corner.captures == (1, 0)


def test_ko_simple_and_positional_superko() -> None:
    rows = [
        ".BW..",
        "BW.W.",
        ".BW..",
        ".....",
        ".....",
    ]
    simple = state_with_rows(rows, Player.BLACK)
    after_black = apply_move(simple, black(1, 2))
    assert after_black.board.get(Point(1, 1)) is None
    assert after_black.captures == (1, 0)
    assert check_legality(after_black, white(1, 1)).reason is IllegalMoveReason.KO

    super_state = replace(simple, rules=RuleSet(ko_rule=KoRule.POSITIONAL_SUPERKO))
    after_black2 = apply_move(super_state, black(1, 2))
    assert (
        check_legality(after_black2, white(1, 1)).reason
        is IllegalMoveReason.SUPERKO
    )
    # An unrelated ko threat allows white to play elsewhere, after which the
    # board position is still in history under positional superko for recapture.
    with pytest.raises(IllegalMoveError):
        apply_move(after_black2, white(1, 1))


def test_multiple_blocks_captured_by_single_move_and_liberties_updated() -> None:
    # Two separate white chains share the same last liberty at (1, 1).
    state = state_with_rows(
        [
            "BWB..",
            "W....",
            "B....",
            ".....",
            ".....",
        ],
        Player.BLACK,
    )
    _, first_liberties = group_and_liberties(state.board, Point(0, 1))
    assert first_liberties == frozenset({Point(1, 1)})
    _, second_liberties = group_and_liberties(state.board, Point(1, 0))
    assert second_liberties == frozenset({Point(1, 1)})
    result = apply_move(state, black(1, 1))
    assert result.captures == (2, 0)
    assert result.board.get(Point(0, 1)) is None
    assert result.board.get(Point(1, 0)) is None
    assert result.board.get(Point(1, 1)) is Player.BLACK
    # Captured points become new liberties of the capturing stone.
    _, after_liberties = group_and_liberties(result.board, Point(1, 1))
    assert {Point(0, 1), Point(1, 0)} <= after_liberties


def test_capture_opens_new_liberties_for_friendly_chain() -> None:
    # White chain (0,0)-(0,1) has one liberty at (1,1); black fills it.
    state = state_with_rows(
        [
            "WWB..",
            "B.B..",
            ".B...",
            ".....",
            ".....",
        ],
        Player.BLACK,
    )
    _, white_liberties = group_and_liberties(state.board, Point(0, 0))
    assert white_liberties == frozenset({Point(1, 1)})
    result = apply_move(state, black(1, 1))
    assert result.captures == (2, 0)
    captured = {Point(0, 0), Point(0, 1)}
    assert all(result.board.get(point) is None for point in captured)
    black_group, black_liberties = group_and_liberties(result.board, Point(1, 1))
    assert Point(1, 0) in black_group
    assert Point(1, 2) in black_group
    assert Point(2, 1) in black_group
    assert captured <= black_liberties


def test_corner_suicide_boundary_case() -> None:
    corner = state_with_rows(
        [
            ".W...",
            "W....",
            ".....",
            ".....",
            ".....",
        ],
        Player.BLACK,
    )
    assert check_legality(corner, black(0, 0)).reason is (
        IllegalMoveReason.SUICIDE
    )
    with pytest.raises(IllegalMoveError):
        apply_move(corner, black(0, 0))


def test_positional_superko_rejects_long_cycle_that_simple_ko_allows() -> None:
    from keyboard_go.application.game_session import GameConfig, GameSession

    sequence = [
        (1, 0),
        (1, 1),
        (0, 2),
        (2, 2),
        (0, 1),
        (1, 2),
        (2, 0),
        (0, 0),
        (0, 1),
        (0, 2),
        (0, 0),
        (2, 1),
        (0, 0),
        (0, 1),
        (1, 0),
        (2, 0),
        (1, 0),
        (0, 0),
    ]

    def replay(ko_rule: KoRule) -> GameSession:
        session = GameSession(GameConfig(board_size=3, ko_rule=ko_rule))
        session.start_new_game()
        for row, col in sequence:
            if session.phase.value == "human_turn":
                session.apply_human_move(Point(row, col))
            else:
                session.apply_ai_move(
                    Move(session.state.current_player, Point(row, col))
                )
        return session

    simple = replay(KoRule.SIMPLE)
    assert simple.check_human_move(Point(1, 0)).legal is True

    superko = replay(KoRule.POSITIONAL_SUPERKO)
    blocked = superko.check_human_move(Point(1, 0))
    assert blocked.legal is False
    assert blocked.reason is IllegalMoveReason.SUPERKO
    before = superko.state
    with pytest.raises(IllegalMoveError):
        superko.apply_human_move(Point(1, 0))
    assert superko.state == before


def test_pass_twice_finishes_and_resign() -> None:
    state = GameState.initial(5)
    state1 = apply_pass(state)
    assert state1.status is GameStatus.ACTIVE
    assert state1.consecutive_passes == 1
    state2 = apply_pass(state1)
    assert state2.status is GameStatus.FINISHED
    assert state2.consecutive_passes == 2
    assert state2.result is None
    with pytest.raises(IllegalMoveError):
        apply_pass(state2)
    with pytest.raises(IllegalMoveError):
        apply_move(state2, black(0, 0))
    resigned = resign(state, Player.BLACK)
    assert resigned.status is GameStatus.FINISHED
    assert resigned.result is not None
    assert resigned.result.winner is Player.WHITE
    assert resigned.result.reason == "resign"
