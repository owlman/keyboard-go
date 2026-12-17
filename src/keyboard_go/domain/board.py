from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import Enum


class Player(Enum):
    BLACK = "black"
    WHITE = "white"

    @property
    def opponent(self) -> Player:
        return Player.WHITE if self is Player.BLACK else Player.BLACK


@dataclass(frozen=True, slots=True)
class Point:
    row: int
    col: int

    def is_on_board(self, size: int) -> bool:
        return 0 <= self.row < size and 0 <= self.col < size

    def neighbors(self, size: int) -> Iterator[Point]:
        if self.row > 0:
            yield Point(self.row - 1, self.col)
        if self.row < size - 1:
            yield Point(self.row + 1, self.col)
        if self.col > 0:
            yield Point(self.row, self.col - 1)
        if self.col < size - 1:
            yield Point(self.row, self.col + 1)


Cell = Player | None


@dataclass(frozen=True, slots=True)
class Board:
    size: int
    grid: tuple[tuple[Cell, ...], ...]

    def __post_init__(self) -> None:
        if self.size < 2:
            raise ValueError(f"board size must be >= 2, got {self.size}")
        if len(self.grid) != self.size or any(len(row) != self.size for row in self.grid):
            raise ValueError("grid dimensions do not match board size")

    @classmethod
    def empty(cls, size: int) -> Board:
        if size < 2:
            raise ValueError(f"board size must be >= 2, got {size}")
        empty_row: tuple[Cell, ...] = tuple(None for _ in range(size))
        return cls(size=size, grid=tuple(empty_row for _ in range(size)))

    @classmethod
    def from_rows(cls, rows: Sequence[Sequence[Cell]]) -> Board:
        size = len(rows)
        if size < 2 or any(len(row) != size for row in rows):
            raise ValueError("rows must form a square board of size >= 2")
        grid = tuple(tuple(row) for row in rows)
        return cls(size=size, grid=grid)

    def get(self, point: Point) -> Cell:
        if not point.is_on_board(self.size):
            raise ValueError(f"point {point} is outside board of size {self.size}")
        return self.grid[point.row][point.col]

    def place(self, point: Point, player: Player) -> Board:
        if not point.is_on_board(self.size):
            raise ValueError(f"point {point} is outside board of size {self.size}")
        if self.get(point) is not None:
            raise ValueError(f"point {point} is occupied")
        rows = [list(row) for row in self.grid]
        rows[point.row][point.col] = player
        return Board.from_rows(rows)

    def remove(self, points: frozenset[Point] | set[Point]) -> Board:
        rows = [list(row) for row in self.grid]
        for point in points:
            if not point.is_on_board(self.size):
                raise ValueError(f"point {point} is outside board of size {self.size}")
            rows[point.row][point.col] = None
        return Board.from_rows(rows)

    def neighbors(self, point: Point) -> Iterator[Point]:
        if not point.is_on_board(self.size):
            raise ValueError(f"point {point} is outside board of size {self.size}")
        return point.neighbors(self.size)

    def canonical_bytes(self) -> bytes:
        values: list[int] = []
        for row in self.grid:
            for cell in row:
                if cell is None:
                    values.append(0)
                elif cell is Player.BLACK:
                    values.append(1)
                else:
                    values.append(2)
        return bytes(values)

    def is_full(self) -> bool:
        return all(cell is not None for row in self.grid for cell in row)

    def stone_count(self, player: Player) -> int:
        return sum(1 for row in self.grid for cell in row if cell is player)
