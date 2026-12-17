from __future__ import annotations

from pathlib import Path

import pytest

from keyboard_go.application.game_session import GameConfig, GamePhase, GameSession
from keyboard_go.domain.board import Player, Point
from keyboard_go.domain.game_state import Move
from keyboard_go.domain.scoring import AreaScorer
from keyboard_go.infrastructure.persistence import GameRepositoryImpl, PersistenceError
from keyboard_go.infrastructure.sgf import snapshot_from_sgf, snapshot_to_sgf


def make_snapshot(size: int = 9, komi: float = 6.5):
    session = GameSession(
        GameConfig(board_size=size, komi=komi, difficulty="normal")
    )
    session.start_new_game()
    session.apply_human_move(Point(2, 2))
    session.apply_ai_move(Move(Player.WHITE, Point(3, 3)))
    session.apply_human_move(Point(4, 4))
    session.apply_ai_move(Move(Player.WHITE, None))
    session.apply_human_move(Point(5, 5))
    session.apply_ai_move(Move(Player.WHITE, Point(0, size - 1)))
    return session, session.to_snapshot()


@pytest.mark.parametrize("size", [9, 13, 19])
def test_sgf_roundtrip_all_supported_sizes(size: int) -> None:
    session, snapshot = make_snapshot(size=size, komi=6.5)
    text = snapshot_to_sgf(snapshot)
    assert f"SZ[{size}]" in text
    assert "KM[6.5]" in text
    assert "RU[Chinese]" in text
    restored = snapshot_from_sgf(
        text, GameConfig(board_size=9, komi=7.5, difficulty="hard")
    )
    restored_session = GameSession.from_snapshot(restored)
    assert restored_session.config.board_size == size
    assert restored_session.config.komi == 6.5
    assert restored_session.config.difficulty == "hard"
    assert restored_session.current_move_list() == session.current_move_list()
    assert restored_session.state.board == session.state.board
    assert restored.moves == snapshot.moves


def test_sgf_capture_and_final_score_roundtrip() -> None:
    session = GameSession(GameConfig(board_size=9, komi=7.5, difficulty="normal"))
    session.start_new_game()
    # Capture sequence: white (0,1) is surrounded by black at (0,0), (0,2), (1,1).
    session.apply_human_move(Point(0, 0))
    session.apply_ai_move(Move(Player.WHITE, Point(0, 1)))
    session.apply_human_move(Point(0, 2))
    session.apply_ai_move(Move(Player.WHITE, None))
    session.apply_human_move(Point(1, 1))
    assert session.state.board.get(Point(0, 1)) is None
    session.apply_ai_move(Move(Player.WHITE, None))
    session.apply_human_pass()
    assert session.phase is GamePhase.GAME_OVER
    dead = frozenset({Point(0, 0)})
    score = AreaScorer.score(session.state, dead)
    session.replace_score(score)
    snapshot = session.to_snapshot(dead_stones=dead)
    text = snapshot_to_sgf(snapshot)
    assert "RE[" in text
    restored = snapshot_from_sgf(text, session.config)
    restored_session = GameSession.from_snapshot(restored)
    assert restored_session.phase is GamePhase.GAME_OVER
    assert restored_session.current_move_list() == session.current_move_list()
    assert restored_session.state.board.get(Point(0, 1)) is None
    assert restored_session.state.board.get(Point(1, 1)) is Player.BLACK


def test_sgf_resign_result_roundtrip() -> None:
    session = GameSession(GameConfig(board_size=9, komi=7.5))
    session.start_new_game()
    session.apply_human_move(Point(4, 4))
    session.apply_ai_move(Move(Player.WHITE, Point(3, 3)))
    session.apply_human_resign()
    snapshot = session.to_snapshot()
    text = snapshot_to_sgf(snapshot)
    assert "RE[W+R]" in text
    restored = snapshot_from_sgf(text, session.config)
    restored_session = GameSession.from_snapshot(restored)
    assert restored_session.phase is GamePhase.GAME_OVER
    assert restored_session.state.result is not None
    assert restored_session.state.result.winner is Player.WHITE
    assert restored_session.state.result.reason == "resign"


def test_sgf_finished_without_final_passes_is_completed_on_import() -> None:
    text = "(;GM[1]FF[4]SZ[9]KM[7.5]RU[Chinese]RE[W+7.5];B[dd];W[cc];B[ee])"
    config = GameConfig(board_size=9, komi=7.5)
    snapshot = snapshot_from_sgf(text, config)
    restored = GameSession.from_snapshot(snapshot)
    assert restored.phase is GamePhase.GAME_OVER
    assert restored.current_move_list()[-1].point is None
    assert snapshot.moves[-1].move.point is None


@pytest.mark.parametrize(
    "text",
    [
        "(;GM[1]FF[4]SZ[9]RU[Japanese];B[dd])",
        "(;GM[1]FF[4]SZ[10];B[dd])",
        "(;GM[1]FF[4]SZ[9];W[dd])",
        "(;GM[1]FF[4]SZ[9];B[aa];B[bb])",
        "(;GM[1]FF[4]SZ[9]AB[aa];B[bb])",
        "(;GM[1]FF[4]SZ[9](;B[aa];W[bb]))",
        "(;GM[1]FF[4]SZ[9]RE[W+])",
        "(;GM[1]FF[4]SZ[9])",
        "(;GM[1]FF[4]SZ[9];B[zz])",
    ],
)
def test_sgf_rejects_unsupported_or_malformed_input(text: str) -> None:
    with pytest.raises(ValueError):
        snapshot_from_sgf(text, GameConfig(board_size=9))


def test_sgf_export_wraps_invalid_size_and_reports_persistence_error(
    tmp_path: Path,
) -> None:
    session = GameSession(GameConfig(board_size=7))
    session.start_new_game()
    session.apply_human_move(Point(3, 3))
    snapshot = session.to_snapshot()
    with pytest.raises(ValueError, match="9/13/19"):
        snapshot_to_sgf(snapshot)
    repo = GameRepositoryImpl()
    with pytest.raises(PersistenceError):
        repo.export_sgf(tmp_path / "bad.sgf", snapshot)
