from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from keyboard_go.domain.board import Board, Player, Point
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
    """Chinese area scoring helper with a conservative dead-stone heuristic.

    The scorer itself performs flood-fill area counting using explicit dead
    stones supplied by the caller. :meth:`suggest_dead_stones` adds a bounded
    local heuristic for common enclosed dead groups (for example stones left
    inside the opponent's territory after both players pass). Complex seki and
    unsettled life-and-death remain the user's responsibility through explicit
    marking in the scoring dialog.
    """

    _MAX_AUTO_DEAD_LIBERTIES = 24

    @staticmethod
    def suggest_dead_stones(state: GameState) -> frozenset[Point]:
        """Return a conservative set of stones that look dead locally.

        A chain is suggested as dead only when:
        - it has a bounded number of liberties (open/neutral groups are left
          untouched instead of being guessed),
        - the opponent can fill its liberties consecutively while the owner
          always passes (two-eye groups are not capturable this way), and
        - no small opposing chain shares its liberties in a mutual-life shape
          (the common seki case), and it is not directly adjacent to another
          friendly chain through an empty liberty point.
        """
        if state.status is not GameStatus.FINISHED:
            raise IllegalScoreError("game is not finished")
        board = state.board
        chains = AreaScorer._chains(board)
        dead: set[Point] = set()
        for index, (color, points, liberties) in enumerate(chains):
            if len(liberties) > AreaScorer._MAX_AUTO_DEAD_LIBERTIES:
                continue
            if AreaScorer._touches_other_friendly_chain(
                board, index, color, points, liberties
            ):
                continue
            if not AreaScorer._is_enclosed_in_opponent_territory(
                board, color, points, liberties
            ):
                continue
            if not AreaScorer._is_pass_capturable(board, points, color):
                continue
            if AreaScorer._has_mutual_life(board, index, chains):
                continue
            dead.update(points)
        return frozenset(dead)

    @staticmethod
    def _chains(
        board: Board,
    ) -> list[tuple[Player, frozenset[Point], frozenset[Point]]]:
        size = board.size
        visited: set[Point] = set()
        chains: list[tuple[Player, frozenset[Point], frozenset[Point]]] = []
        for row in range(size):
            for col in range(size):
                start = Point(row, col)
                color = board.get(start)
                if color is None or start in visited:
                    continue
                stack = [start]
                visited.add(start)
                points: set[Point] = set()
                liberties: set[Point] = set()
                while stack:
                    current = stack.pop()
                    points.add(current)
                    for neighbor in current.neighbors(size):
                        cell = board.get(neighbor)
                        if cell is None:
                            liberties.add(neighbor)
                        elif cell is color and neighbor not in visited:
                            visited.add(neighbor)
                            stack.append(neighbor)
                chains.append((color, frozenset(points), frozenset(liberties)))
        return chains

    @staticmethod
    def _is_enclosed_in_opponent_territory(
        board: Board,
        color: Player,
        points: frozenset[Point],
        liberties: frozenset[Point],
    ) -> bool:
        """Return True when liberties sit in a small cavity walled off by opponent.

        Open-board chains have their liberty region reach the board edge or a
        friendly stone, so they are deliberately never auto-marked dead.
        """
        size = board.size
        opponent = color.opponent
        visited: set[Point] = set()
        region_size = 0
        for liberty in liberties:
            if liberty in visited:
                continue
            borders: set[Player] = set()
            queue: deque[Point] = deque([liberty])
            visited.add(liberty)
            while queue:
                current = queue.popleft()
                region_size += 1
                if (
                    current.row in (0, size - 1)
                    or current.col in (0, size - 1)
                ):
                    return False
                for neighbor in current.neighbors(size):
                    cell = board.get(neighbor)
                    if cell is None:
                        if neighbor not in visited:
                            visited.add(neighbor)
                            queue.append(neighbor)
                    elif neighbor not in points:
                        borders.add(cell)
            if borders != {opponent}:
                return False
        return region_size <= max(8, len(points) * 4)

    @staticmethod
    def _touches_other_friendly_chain(
        board: Board,
        index: int,
        color: Player,
        points: frozenset[Point],
        liberties: frozenset[Point],
    ) -> bool:
        for liberty in liberties:
            for neighbor in liberty.neighbors(board.size):
                if board.get(neighbor) is color and neighbor not in points:
                    return True
        return False

    @staticmethod
    def _has_mutual_life(
        board: Board,
        index: int,
        chains: list[tuple[Player, frozenset[Point], frozenset[Point]]],
    ) -> bool:
        color, _points, liberties = chains[index]
        opponent = color.opponent
        for other_index, (other_color, other_points, other_liberties) in enumerate(
            chains
        ):
            if other_color is not opponent or other_index == index:
                continue
            if not (other_liberties & liberties):
                continue
            if len(other_liberties) > AreaScorer._MAX_AUTO_DEAD_LIBERTIES:
                continue
            if AreaScorer._is_pass_capturable(board, other_points, opponent):
                return True
        return False

    @staticmethod
    def _is_pass_capturable(
        board: Board, chain_points: frozenset[Point], color: Player
    ) -> bool:
        """Can the opponent capture this chain while its owner always passes?"""
        size = board.size
        attacker = color.opponent
        grid: list[list[Player | None]] = [
            [board.get(Point(r, c)) for c in range(size)] for r in range(size)
        ]
        target = set(chain_points)
        max_moves = size * size
        moves = 0
        while moves < max_moves:
            liberties = {
                neighbor
                for point in target
                for neighbor in point.neighbors(size)
                if grid[neighbor.row][neighbor.col] is None
            }
            if not liberties:
                return False
            if len(liberties) == 1:
                return True
            moved = False
            for candidate in sorted(liberties, key=lambda p: (p.row, p.col)):
                if AreaScorer._try_attacker_move(
                    grid, candidate, attacker, len(liberties) == 1
                ):
                    moves += 1
                    moved = True
                    break
            if not moved:
                return False
        return False

    @staticmethod
    def _try_attacker_move(
        grid: list[list[Player | None]],
        point: Point,
        attacker: Player,
        capture_expected: bool = False,
    ) -> bool:
        size = len(grid)
        owner = attacker.opponent

        def group_and_liberties(
            start_row: int, start_col: int, color: Player
        ) -> tuple[set[Point], set[Point]]:
            group: set[Point] = set()
            liberties: set[Point] = set()
            stack = [(start_row, start_col)]
            while stack:
                row, col = stack.pop()
                current = Point(row, col)
                if current in group:
                    continue
                group.add(current)
                for nr, nc in ((row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1)):
                    if not (0 <= nr < size and 0 <= nc < size):
                        continue
                    cell = grid[nr][nc]
                    if cell is None:
                        liberties.add(Point(nr, nc))
                    elif cell is color and Point(nr, nc) not in group:
                        stack.append((nr, nc))
            return group, liberties

        if grid[point.row][point.col] is not None:
            return False
        grid[point.row][point.col] = attacker
        captured: set[Point] = set()
        for nr, nc in (
            (point.row - 1, point.col),
            (point.row + 1, point.col),
            (point.row, point.col - 1),
            (point.row, point.col + 1),
        ):
            if not (0 <= nr < size and 0 <= nc < size):
                continue
            if grid[nr][nc] is not owner:
                continue
            owner_group, owner_liberties = group_and_liberties(nr, nc, owner)
            if not owner_liberties:
                captured.update(owner_group)
        for captured_point in captured:
            grid[captured_point.row][captured_point.col] = None
        attacker_group, attacker_liberties = group_and_liberties(
            point.row, point.col, attacker
        )
        if attacker_liberties or captured:
            return True
        # Illegal suicide: revert the trial stone.
        _ = attacker_group
        grid[point.row][point.col] = None
        return False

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


def list_stone_groups(
    board: Board,
) -> list[tuple[Player, frozenset[Point]]]:
    """Return all connected stone groups in board order.

    Used by the scoring dialog so users can mark whole chains as dead
    without duplicating flood-fill logic from :class:`AreaScorer`.
    """
    return [
        (color, points) for color, points, _ in AreaScorer._chains(board)
    ]
