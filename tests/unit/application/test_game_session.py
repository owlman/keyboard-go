from __future__ import annotations

import pytest

from keyboard_go.application.game_session import (
    Actor,
    GameConfig,
    GamePhase,
    GameSession,
    InvalidPhaseError,
    SnapshotError,
    UndoUnavailableError,
)
from keyboard_go.domain.board import Player, Point
from keyboard_go.domain.game_state import Move
from keyboard_go.domain.scoring import ScoreSummary


def test_config_validation() -> None:
    with pytest.raises(ValueError):
        GameConfig(board_size=1)
    with pytest.raises(ValueError):
        GameConfig(board_size=26)
    with pytest.raises(ValueError):
        GameConfig(human_color=Player.WHITE)
    with pytest.raises(ValueError):
        GameConfig(difficulty="")


def test_human_ai_move_sequence_undo_and_phase() -> None:
    session = GameSession(GameConfig(board_size=9, difficulty="normal"))
    assert session.phase is GamePhase.IDLE
    with pytest.raises(InvalidPhaseError):
        session.apply_human_move(Point(0, 0))
    session.start_new_game()
    assert session.phase is GamePhase.HUMAN_TURN
    human_move = session.apply_human_move(Point(4, 4))
    assert human_move.current_player is Player.WHITE
    assert session.phase is GamePhase.AI_THINKING
    with pytest.raises(InvalidPhaseError):
        session.apply_human_move(Point(3, 3))
    ai_move = session.apply_ai_move(Move(Player.WHITE, Point(3, 3)))
    assert ai_move.current_player is Player.BLACK
    assert session.phase is GamePhase.HUMAN_TURN
    assert [r.actor for r in session.records] == [Actor.HUMAN, Actor.AI]
    assert session.can_undo() is True
    restored = session.undo()
    assert restored.board.get(Point(4, 4)) is None
    assert restored.board.get(Point(3, 3)) is None
    assert session.phase is GamePhase.HUMAN_TURN
    assert len(session.records) == 0

    session.apply_human_move(Point(4, 4))
    with pytest.raises(UndoUnavailableError):
        session.undo()


def test_pass_pass_finishes_and_undo_conditions() -> None:
    session = GameSession(GameConfig(board_size=9, difficulty="normal"))
    session.start_new_game()
    session.apply_human_pass()
    assert session.phase is GamePhase.AI_THINKING
    session.apply_ai_move(Move(Player.WHITE, None))
    assert session.phase is GamePhase.GAME_OVER
    assert session.state.is_finished
    assert session.state.result is None
    assert session.can_undo() is False
    with pytest.raises(UndoUnavailableError):
        session.undo()
    assert [r.actor for r in session.records] == [Actor.HUMAN, Actor.AI]


def test_resign_and_finish_with_score() -> None:
    session = GameSession(GameConfig(board_size=9, difficulty="normal"))
    session.start_new_game()
    result = session.apply_human_resign()
    assert session.phase is GamePhase.GAME_OVER
    assert result.result is not None
    assert result.result.winner is Player.WHITE
    assert result.result.reason == "resign"
    assert session.resign_loser is Player.BLACK

    session2 = GameSession(GameConfig(board_size=9, komi=7.5, difficulty="normal"))
    session2.start_new_game()
    session2.apply_human_pass()
    session2.apply_ai_move(Move(Player.WHITE, None))
    score = ScoreSummary(1, 2, Player.WHITE, 1, "engine")
    final_state = session2.finish_with_score(score)
    assert final_state.result is not None
    assert final_state.result.winner is Player.WHITE
    assert final_state.result.black_score == 1
    assert final_state.result.white_score == 2
    session3 = GameSession(GameConfig(board_size=9, difficulty="normal"))
    session3.start_new_game()
    with pytest.raises(InvalidPhaseError):
        session3.finish_with_score(score)


def test_snapshot_roundtrip_and_validation() -> None:
    session = GameSession(GameConfig(board_size=9, difficulty="hard"))
    session.start_new_game()
    session.apply_human_move(Point(2, 2))
    session.apply_ai_move(Move(Player.WHITE, Point(6, 6)))
    snapshot = session.to_snapshot()
    restored = GameSession.from_snapshot(snapshot)
    assert restored.config == session.config
    assert restored.phase is GamePhase.HUMAN_TURN
    assert restored.current_move_list() == session.current_move_list()
    assert restored.state.board.get(Point(2, 2)) is Player.BLACK
    assert restored.state.board.get(Point(6, 6)) is Player.WHITE

    bad = snapshot.__class__(
        schema_version=2,
        config=snapshot.config,
        moves=snapshot.moves,
        resign_loser=None,
    )
    with pytest.raises(SnapshotError):
        GameSession.from_snapshot(bad)

    with pytest.raises(SnapshotError):
        GameSession.from_snapshot(
            snapshot.__class__(
                schema_version=1,
                config=snapshot.config,
                moves=(
                    session.records[0].__class__(
                        actor=Actor.AI,
                        move=Move(Player.BLACK, Point(0, 0)),
                    ),
                ),
                resign_loser=None,
            )
        )


def test_undo_removes_one_human_ai_pair_from_multiple_rounds() -> None:
    session = GameSession(GameConfig(board_size=9, difficulty="normal"))
    session.start_new_game()
    session.apply_human_move(Point(2, 2))
    session.apply_ai_move(Move(Player.WHITE, Point(6, 6)))
    session.apply_human_move(Point(3, 3))
    session.apply_ai_move(Move(Player.WHITE, Point(6, 7)))
    assert len(session.records) == 4
    restored = session.undo()
    assert restored.board.get(Point(3, 3)) is None
    assert restored.board.get(Point(6, 7)) is None
    assert restored.board.get(Point(2, 2)) is Player.BLACK
    assert restored.board.get(Point(6, 6)) is Player.WHITE
    assert len(session.records) == 2
    assert session.phase is GamePhase.HUMAN_TURN
    session.undo()
    assert session.state.board.get(Point(2, 2)) is None
    assert session.state.board.get(Point(6, 6)) is None
    assert len(session.records) == 0


def test_undo_unavailable_after_resign_and_pass_pair() -> None:
    resigned = GameSession(GameConfig(board_size=9, difficulty="normal"))
    resigned.start_new_game()
    resigned.apply_human_move(Point(4, 4))
    resigned.apply_ai_move(Move(Player.WHITE, Point(3, 3)))
    resigned.apply_human_resign()
    assert resigned.phase is GamePhase.GAME_OVER
    assert resigned.can_undo() is False
    with pytest.raises(UndoUnavailableError):
        resigned.undo()

    passed = GameSession(GameConfig(board_size=9, difficulty="normal"))
    passed.start_new_game()
    passed.apply_human_pass()
    passed.apply_ai_move(Move(Player.WHITE, None))
    assert passed.phase is GamePhase.GAME_OVER
    assert passed.can_undo() is False
    with pytest.raises(UndoUnavailableError):
        passed.undo()


def test_snapshot_finished_preserves_result_and_dead_stones() -> None:
    session = GameSession(GameConfig(board_size=9, komi=7.5, difficulty="normal"))
    session.start_new_game()
    session.apply_human_move(Point(4, 4))
    session.apply_ai_move(Move(Player.WHITE, Point(3, 3)))
    session.apply_human_pass()
    session.apply_ai_move(Move(Player.WHITE, None))
    assert session.phase is GamePhase.GAME_OVER
    # A pass+pass game ends with result None until the UI applies scoring.
    assert session.state.result is None
    session.finish_with_score(ScoreSummary(3, 12.5, Player.WHITE, 9.5, "local"))
    dead = frozenset({Point(4, 4)})
    snapshot = session.to_snapshot(dead_stones=dead)
    assert snapshot.dead_stones == dead
    assert snapshot.result is not None
    restored = GameSession.from_snapshot(snapshot)
    assert restored.phase is GamePhase.GAME_OVER
    assert restored.state.result == snapshot.result
    assert restored.state.result is not None
    assert restored.state.result.black_score == 3
    assert restored.state.result.white_score == 12.5

    bad_dead = snapshot.__class__(
        schema_version=1,
        config=snapshot.config,
        moves=snapshot.moves,
        resign_loser=None,
        dead_stones=frozenset({Point(8, 8)}),
        result=None,
    )
    with pytest.raises(SnapshotError):
        GameSession.from_snapshot(bad_dead)

    with pytest.raises(SnapshotError):
        GameSession.from_snapshot(
            snapshot.__class__(
                schema_version=1,
                config=snapshot.config,
                moves=(),
                result=snapshot.result,
            )
        )


def test_13_board_session_supports_center_and_edge_moves() -> None:
    session = GameSession(GameConfig(board_size=13, difficulty="normal"))
    session.start_new_game()
    session.apply_human_move(Point(6, 6))
    assert session.state.board.size == 13
    assert session.state.board.get(Point(6, 6)) is Player.BLACK
    assert session.state.board.get(Point(12, 12)) is None
    session.apply_ai_move(Move(Player.WHITE, Point(12, 12)))
    assert session.state.board.get(Point(12, 12)) is Player.WHITE
    assert session.phase is GamePhase.HUMAN_TURN


def test_rollback_pending_human_move() -> None:
    session = GameSession(GameConfig(board_size=9, difficulty="normal"))
    session.start_new_game()
    session.apply_human_move(Point(4, 4))
    rolled = session.rollback_pending_human_move()
    assert rolled.board.get(Point(4, 4)) is None
    assert session.phase is GamePhase.HUMAN_TURN
    assert len(session.records) == 0
