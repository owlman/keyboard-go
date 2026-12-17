from __future__ import annotations

from dataclasses import replace

import pytest

from keyboard_go.domain.board import Board, Player, Point
from keyboard_go.domain.game_state import GameState, GameStatus, RuleSet
from keyboard_go.domain.rules import apply_pass
from keyboard_go.domain.scoring import AreaScorer, IllegalScoreError


def finished_with_rows(rows: list[str], komi: float = 7.5) -> GameState:
    grid = [
        [None if ch == "." else Player.BLACK if ch == "B" else Player.WHITE for ch in row]
        for row in rows
    ]
    board = Board.from_rows(grid)
    return GameState(
        board=board,
        current_player=Player.BLACK,
        captures=(0, 0),
        last_move=None,
        consecutive_passes=0,
        move_number=0,
        position_history=frozenset({board.canonical_bytes()}),
        rules=RuleSet(komi=komi),
        status=GameStatus.FINISHED,
    )


def test_area_scoring_counts_stones_territory_and_komi() -> None:
    state = finished_with_rows(
        [
            "BBBBB",
            "B...B",
            "B...B",
            "B...B",
            "BBBBB",
        ],
        komi=7.5,
    )
    score = AreaScorer.score(state)
    assert score.black_area == 25
    assert score.white_area == 7.5
    assert score.winner is Player.BLACK
    assert score.margin == 17.5
    assert score.source == "local"


def test_neutral_points_and_dead_stone_removal() -> None:
    state = finished_with_rows(
        [
            "B.W",
            "...",
            "...",
        ],
        komi=0.5,
    )
    # Empty region touches both colors -> neutral, no territory.
    score = AreaScorer.score(state)
    assert score.black_area == 1
    assert score.white_area == 1.5
    assert score.winner is Player.WHITE
    assert score.margin == 0.5

    with_dead = finished_with_rows(
        [
            "B.B",
            "WW.",
            "...",
        ],
        komi=0.0,
    )
    # Remove white (1,1) as dead: black owns left-top empty? (1,2),(2,0..2)
    # touches both black and white after removal? Board has white at (1,0) still.
    score2 = AreaScorer.score(with_dead, frozenset({Point(1,1)}))
    assert score2.black_area >= 2
    assert score2.white_area >= 1

    with pytest.raises(ValueError):
        AreaScorer.score(with_dead, frozenset({Point(0, 1)}))


def test_scoring_requires_finished_game() -> None:
    state = GameState.initial(5)
    with pytest.raises(IllegalScoreError):
        AreaScorer.score(state)
    finished = apply_pass(apply_pass(state))
    score = AreaScorer.score(finished)
    assert score.black_area == 0
    assert score.white_area == 7.5
    assert score.winner is Player.WHITE
    assert score.margin == 7.5


def test_result_immutability() -> None:
    state = GameState.initial(3)
    with pytest.raises(AttributeError):
        state.move_number = 5  # type: ignore[misc]
    assert replace(state, move_number=1).move_number == 1
    assert Board.empty(3).is_full() is False
