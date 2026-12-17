from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from keyboard_go.domain.board import Player, Point
from keyboard_go.domain.game_state import GameState, GameStatus


@dataclass(frozen=True, slots=True)
class ScoreSummary:
    black_area: float
    white_area: float
    winner: Player
    margin: float
    source: str  # "engine" | "local"


class IllegalScoreError(Exception):
    """Raised when final scoring cannot be performed on the given state."""


class AreaScorer:
    """Chinese area scoring helper.

    This local scorer is a straightforward flood-fill implementation without
    life-and-death resolution. Dead stones may be supplied by the caller.
    """

    @staticmethod
    def score(
        state: GameState, dead_stones: frozenset[Point] = frozenset()
    ) -> ScoreSummary:
        if state.status is not GameStatus.FINISHED:
            raise IllegalScoreError("game is not finished")
        board = state.board
        size = board.size
        for point in dead_stones:
            if not point.is_on_board(size):
                raise ValueError(f"dead stone point {point} is outside board")
            if board.get(point) is None:
                raise ValueError(f"dead stone point {point} has no stone")

        effective_grid: list[list[Player | None]] = [
            [board.get(Point(r, c)) for c in range(size)] for r in range(size)
        ]
        for point in dead_stones:
            effective_grid[point.row][point.col] = None

        visited: set[Point] = set()
        territory_black = 0
        territory_white = 0
        for row in range(size):
            for col in range(size):
                start = Point(row, col)
                if effective_grid[row][col] is not None or start in visited:
                    continue
                region: list[Point] = []
                borders: set[Player] = set()
                queue: deque[Point] = deque([start])
                visited.add(start)
                while queue:
                    current = queue.popleft()
                    region.append(current)
                    for neighbor in current.neighbors(size):
                        cell = effective_grid[neighbor.row][neighbor.col]
                        if cell is None:
                            if neighbor not in visited:
                                visited.add(neighbor)
                                queue.append(neighbor)
                        else:
                            borders.add(cell)
                if borders == {Player.BLACK}:
                    territory_black += len(region)
                elif borders == {Player.WHITE}:
                    territory_white += len(region)

        black_stones = sum(
            1 for row in effective_grid for cell in row if cell is Player.BLACK
        )
        white_stones = sum(
            1 for row in effective_grid for cell in row if cell is Player.WHITE
        )
        black_area = float(black_stones + territory_black)
        white_area = float(white_stones + territory_white) + state.rules.komi
        if black_area >= white_area:
            winner = Player.BLACK
            margin = black_area - white_area
        else:
            winner = Player.WHITE
            margin = white_area - black_area
        return ScoreSummary(
            black_area=black_area,
            white_area=white_area,
            winner=winner,
            margin=margin,
            source="local",
        )
