from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from keyboard_go.domain.board import Board, Player, Point


class KoRule(Enum):
    SIMPLE = "simple"
    POSITIONAL_SUPERKO = "superko"


class GameStatus(Enum):
    ACTIVE = "active"
    FINISHED = "finished"


@dataclass(frozen=True, slots=True)
class RuleSet:
    ko_rule: KoRule = KoRule.SIMPLE
    komi: float = 7.5


@dataclass(frozen=True, slots=True)
class Move:
    player: Player
    point: Point | None  # None means pass

    @property
    def is_pass(self) -> bool:
        return self.point is None


@dataclass(frozen=True, slots=True)
class GameResult:
    winner: Player
    margin: float
    reason: str
    black_score: float | None = None
    white_score: float | None = None


@dataclass(frozen=True, slots=True)
class GameState:
    board: Board
    current_player: Player
    captures: tuple[int, int]  # (black captured stones, white captured stones)
    last_move: Move | None
    consecutive_passes: int
    move_number: int
    position_history: frozenset[bytes]
    rules: RuleSet
    status: GameStatus = GameStatus.ACTIVE
    result: GameResult | None = None
    previous_position: bytes | None = None

    @property
    def is_finished(self) -> bool:
        return self.status is GameStatus.FINISHED

    @classmethod
    def initial(cls, size: int, rules: RuleSet | None = None) -> GameState:
        board = Board.empty(size)
        return cls(
            board=board,
            current_player=Player.BLACK,
            captures=(0, 0),
            last_move=None,
            consecutive_passes=0,
            move_number=0,
            position_history=frozenset({board.canonical_bytes()}),
            rules=rules or RuleSet(),
            status=GameStatus.ACTIVE,
            result=None,
            previous_position=None,
        )
