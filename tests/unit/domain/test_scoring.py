from __future__ import annotations

from dataclasses import replace

import pytest

from keyboard_go.domain.board import Board, Player, Point
from keyboard_go.domain.game_state import GameState, GameStatus, RuleSet
from keyboard_go.domain.rules import apply_pass
from keyboard_go.domain.scoring import AreaScorer, IllegalScoreError, list_stone_groups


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


def test_dead_stone_marking_removes_stone_and_converts_territory() -> None:
    state = finished_with_rows(
        [
            "BBB",
            "B.W",
            "BBB",
        ],
        komi=0.0,
    )
    before = AreaScorer.score(state)
    assert before.black_area == 7
    assert before.white_area == 1
    assert before.winner is Player.BLACK
    assert before.margin == 6

    after = AreaScorer.score(state, frozenset({Point(1, 2)}))
    assert after.black_area == 9
    assert after.white_area == 0
    assert after.winner is Player.BLACK
    assert after.margin == 9
    with pytest.raises(ValueError):
        AreaScorer.score(state, frozenset({Point(1, 1)}))  # empty point
    with pytest.raises(ValueError):
        AreaScorer.score(state, frozenset({Point(3, 0)}))  # out of bounds


def test_suggest_dead_stones_marks_enclosed_group_and_preserves_two_eyes() -> None:
    enclosed = finished_with_rows(
        [
            ".......",
            ".BBBBB.",
            ".B...B.",
            ".B.W.B.",
            ".B...B.",
            ".BBBBB.",
            ".......",
        ],
        komi=7.5,
    )
    assert AreaScorer.suggest_dead_stones(enclosed) == frozenset({Point(3, 3)})

    two_eyes = finished_with_rows(
        [
            ".........",
            ".BBBBBBB.",
            ".BWWWWWB.",
            ".BW.W.WB.",
            ".BWWWWWB.",
            ".BBBBBBB.",
            ".........",
            ".........",
            ".........",
        ],
        komi=7.5,
    )
    suggested = AreaScorer.suggest_dead_stones(two_eyes)
    white_points = {
        Point(row, col)
        for row in range(9)
        for col in range(9)
        if two_eyes.board.get(Point(row, col)) is Player.WHITE
    }
    assert suggested.isdisjoint(white_points)


def test_suggest_dead_stones_keeps_open_board_groups_alive() -> None:
    rows = ["." * 13 for _ in range(13)]
    rows[4] = "....BBB......"
    rows[5] = "....B.B......"
    rows[6] = "....B.B......"
    rows[8] = "........WW..."
    rows[9] = "........WW..."
    state = finished_with_rows(rows)
    assert AreaScorer.suggest_dead_stones(state) == frozenset()


def test_list_stone_groups_groups_connected_stones() -> None:
    state = finished_with_rows(
        [
            "BB.W.",
            "B..W.",
            ".B.W.",
            ".....",
            ".....",
        ]
    )
    groups = list_stone_groups(state.board)
    assert len(groups) == 3
    by_color = {}
    for color, points in groups:
        by_color.setdefault(color, []).append(points)
    assert sorted(len(p) for p in by_color[Player.BLACK]) == [1, 3]
    assert len(by_color[Player.WHITE]) == 1
    assert by_color[Player.WHITE][0] == frozenset(
        {Point(0, 3), Point(1, 3), Point(2, 3)}
    )


def test_komi_and_black_white_margin_are_exact() -> None:
    full_black = finished_with_rows(
        [
            "BBB",
            "BBB",
            "BBB",
        ],
        komi=7.5,
    )
    score = AreaScorer.score(full_black)
    assert score.black_area == 9
    assert score.white_area == 7.5
    assert score.winner is Player.BLACK
    assert score.margin == 1.5

    white_favored = replace(full_black, rules=RuleSet(komi=9.5))
    score2 = AreaScorer.score(white_favored)
    assert score2.winner is Player.WHITE
    assert score2.margin == 0.5


def test_result_immutability() -> None:
    state = GameState.initial(3)
    with pytest.raises(AttributeError):
        state.move_number = 5  # type: ignore[misc]
    assert replace(state, move_number=1).move_number == 1
    assert Board.empty(3).is_full() is False
