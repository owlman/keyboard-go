from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from keyboard_go.domain.board import Player, Point
from keyboard_go.domain.game_state import (
    GameResult,
    GameState,
    GameStatus,
    KoRule,
    Move,
    RuleSet,
)
from keyboard_go.domain.rules import (
    IllegalMoveError,
    LegalityResult,
    apply_move,
    apply_pass,
    resign,
)
from keyboard_go.domain.scoring import ScoreSummary


class GamePhase(Enum):
    IDLE = "idle"
    HUMAN_TURN = "human_turn"
    VALIDATING = "validating"
    AI_THINKING = "ai_thinking"
    GAME_OVER = "game_over"


class Actor(Enum):
    HUMAN = "human"
    AI = "ai"


@dataclass(frozen=True, slots=True)
class Difficulty:
    name: str
    label: str
    max_visits: int
    max_time_s: float


@dataclass(frozen=True, slots=True)
class GameConfig:
    board_size: int = 9
    komi: float = 7.5
    difficulty: str = "normal"
    ko_rule: KoRule = KoRule.POSITIONAL_SUPERKO
    human_color: Player = Player.BLACK

    def __post_init__(self) -> None:
        if not 2 <= self.board_size <= 25:
            raise ValueError("board_size must be between 2 and 25")
        if self.human_color is not Player.BLACK:
            raise ValueError("MVP 仅支持人类执黑先行")
        if not self.difficulty:
            raise ValueError("difficulty must not be empty")


DEFAULT_DIFFICULTIES: dict[str, Difficulty] = {
    "easy": Difficulty(name="easy", label="简单", max_visits=50, max_time_s=0.5),
    "normal": Difficulty(name="normal", label="普通", max_visits=200, max_time_s=1.5),
    "hard": Difficulty(name="hard", label="困难", max_visits=800, max_time_s=3.0),
}


def get_difficulty(name: str) -> Difficulty:
    try:
        return DEFAULT_DIFFICULTIES[name]
    except KeyError as exc:
        raise ValueError(f"未知难度：{name}") from exc


@dataclass(frozen=True, slots=True)
class MoveRecord:
    actor: Actor
    move: Move


@dataclass(frozen=True, slots=True)
class GameSnapshot:
    schema_version: int
    config: GameConfig
    moves: tuple[MoveRecord, ...]
    resign_loser: Player | None = None
    dead_stones: frozenset[Point] = frozenset()
    result: GameResult | None = None


class SessionError(Exception):
    pass


class InvalidPhaseError(SessionError):
    pass


class UndoUnavailableError(SessionError):
    pass


class SnapshotError(ValueError):
    pass


class GameSession:
    def __init__(self, config: GameConfig) -> None:
        self._config = config
        self._states: list[GameState] = []
        self._records: list[MoveRecord] = []
        self._phase = GamePhase.IDLE
        self._resign_loser: Player | None = None

    @property
    def config(self) -> GameConfig:
        return self._config

    @property
    def phase(self) -> GamePhase:
        return self._phase

    @property
    def has_state(self) -> bool:
        return bool(self._states)

    @property
    def state(self) -> GameState:
        if not self._states:
            raise SessionError("对局尚未开始")
        return self._states[-1]

    @property
    def human_color(self) -> Player:
        return self._config.human_color

    @property
    def ai_color(self) -> Player:
        return self._config.human_color.opponent

    @property
    def records(self) -> tuple[MoveRecord, ...]:
        return tuple(self._records)

    @property
    def resign_loser(self) -> Player | None:
        return self._resign_loser

    def current_move_list(self) -> tuple[Move, ...]:
        return tuple(record.move for record in self._records)

    def new_game(self, config: GameConfig) -> None:
        """在当前会话对象上切换配置并重置状态，保持外部持有的 session 引用有效。"""
        self._config = config
        self.start_new_game()

    def start_new_game(self) -> None:
        initial = GameState.initial(
            self._config.board_size,
            rules=type(self).__rules(self._config),
        )
        self._states = [initial]
        self._records = []
        self._resign_loser = None
        # MVP 只允许人类执黑，因此开局一定是人类的回合。
        self._phase = (
            GamePhase.HUMAN_TURN
            if initial.current_player is self.human_color
            else GamePhase.AI_THINKING
        )

    @staticmethod
    def __rules(config: GameConfig) -> RuleSet:
        return RuleSet(ko_rule=config.ko_rule, komi=config.komi)

    def _require_phase(self, expected: GamePhase) -> None:
        if self._phase is not expected:
            raise InvalidPhaseError(
                f"当前阶段为 {self._phase.value}，需要 {expected.value}"
            )

    def check_human_move(self, point: Point) -> LegalityResult:
        self._require_phase(GamePhase.HUMAN_TURN)
        move = Move(player=self.human_color, point=point)
        from keyboard_go.domain.rules import check_legality

        return check_legality(self.state, move)

    def apply_human_move(self, point: Point) -> GameState:
        self._require_phase(GamePhase.HUMAN_TURN)
        move = Move(player=self.human_color, point=point)
        new_state = apply_move(self.state, move)
        self._states.append(new_state)
        self._records.append(MoveRecord(actor=Actor.HUMAN, move=move))
        self._phase = GamePhase.AI_THINKING
        return new_state

    def apply_human_pass(self) -> GameState:
        self._require_phase(GamePhase.HUMAN_TURN)
        new_state = apply_pass(self.state)
        self._states.append(new_state)
        self._records.append(
            MoveRecord(actor=Actor.HUMAN, move=Move(player=self.human_color, point=None))
        )
        self._phase = (
            GamePhase.GAME_OVER if new_state.is_finished else GamePhase.AI_THINKING
        )
        return new_state

    def apply_human_resign(self) -> GameState:
        self._require_phase(GamePhase.HUMAN_TURN)
        new_state = resign(self.state, self.human_color)
        self._states[-1] = new_state
        self._resign_loser = self.human_color
        self._phase = GamePhase.GAME_OVER
        return new_state

    def apply_ai_move(self, move: Move) -> GameState:
        self._require_phase(GamePhase.AI_THINKING)
        if move.player is not self.ai_color:
            raise InvalidPhaseError("AI 落子颜色不匹配")
        new_state = (
            apply_pass(self.state)
            if move.point is None
            else apply_move(self.state, move)
        )
        self._states.append(new_state)
        self._records.append(MoveRecord(actor=Actor.AI, move=move))
        self._phase = (
            GamePhase.GAME_OVER if new_state.is_finished else GamePhase.HUMAN_TURN
        )
        return new_state

    def apply_ai_resign(self) -> GameState:
        self._require_phase(GamePhase.AI_THINKING)
        new_state = resign(self.state, self.ai_color)
        self._states[-1] = new_state
        self._resign_loser = self.ai_color
        self._phase = GamePhase.GAME_OVER
        return new_state

    def rollback_pending_human_move(self) -> GameState:
        self._require_phase(GamePhase.AI_THINKING)
        if not self._records or self._records[-1].actor is not Actor.HUMAN:
            raise InvalidPhaseError("没有可回滚的人类落子")
        self._records.pop()
        self._states.pop()
        self._resign_loser = None
        self._phase = GamePhase.HUMAN_TURN
        return self.state

    def can_undo(self) -> bool:
        return (
            self._phase is GamePhase.HUMAN_TURN
            and len(self._records) >= 2
            and self._records[-1].actor is Actor.AI
            and self._records[-2].actor is Actor.HUMAN
        )

    def undo(self) -> GameState:
        if not self.can_undo():
            raise UndoUnavailableError("当前没有可悔棋的一组成对落子")
        self._records.pop()
        self._records.pop()
        self._states.pop()
        self._states.pop()
        self._resign_loser = None
        self._phase = GamePhase.HUMAN_TURN
        return self.state

    def finish_with_score(self, score: ScoreSummary) -> GameState:
        self._require_phase(GamePhase.GAME_OVER)
        current = self.state
        if not current.is_finished:
            raise InvalidPhaseError("对局尚未结束")
        if current.result is not None:
            return current
        return self._store_score(current, score)

    def replace_score(self, score: ScoreSummary) -> GameState:
        """Replace an area-scoring result after dead-stone marking changes."""
        self._require_phase(GamePhase.GAME_OVER)
        current = self.state
        if not current.is_finished:
            raise InvalidPhaseError("对局尚未结束")
        if current.result is not None and current.result.reason == "resign":
            raise InvalidPhaseError("认负对局不能重新计分")
        return self._store_score(current, score)

    def _store_score(self, current: GameState, score: ScoreSummary) -> GameState:
        result = GameResult(
            winner=score.winner,
            margin=score.margin,
            reason="engine_final_score" if score.source == "engine" else "score",
            black_score=score.black_area,
            white_score=score.white_area,
        )
        new_state = GameState(
            board=current.board,
            current_player=current.current_player,
            captures=current.captures,
            last_move=current.last_move,
            consecutive_passes=current.consecutive_passes,
            move_number=current.move_number,
            position_history=current.position_history,
            rules=current.rules,
            status=GameStatus.FINISHED,
            result=result,
            previous_position=current.previous_position,
        )
        self._states[-1] = new_state
        return new_state

    def to_snapshot(
        self, dead_stones: frozenset[Point] = frozenset()
    ) -> GameSnapshot:
        if not self._states:
            raise SessionError("对局尚未开始，无法保存")
        result = self.state.result if self._phase is GamePhase.GAME_OVER else None
        return GameSnapshot(
            schema_version=1,
            config=self._config,
            moves=tuple(self._records),
            resign_loser=self._resign_loser,
            dead_stones=frozenset(dead_stones),
            result=result,
        )

    def restore(self, snapshot: GameSnapshot) -> None:
        """用存档快照原地替换当前会话，保持 controller/UI 持有的 session 引用不变。"""
        restored = GameSession.from_snapshot(snapshot)
        self._config = restored._config
        self._states = restored._states
        self._records = restored._records
        self._phase = restored._phase
        self._resign_loser = restored._resign_loser

    @classmethod
    def from_snapshot(
        cls, snapshot: GameSnapshot, *, require_stable: bool = True
    ) -> GameSession:
        if snapshot.schema_version != 1:
            raise SnapshotError(f"不支持的存档版本：{snapshot.schema_version}")
        session = cls(snapshot.config)
        session.start_new_game()
        for record in snapshot.moves:
            if session.phase is GamePhase.GAME_OVER:
                raise SnapshotError("对局结束后不应继续出现落子记录")
            move = record.move
            if record.actor is Actor.HUMAN:
                if move.player is not session.human_color:
                    raise SnapshotError("人类落子记录颜色与配置不符")
                if session.phase is not GamePhase.HUMAN_TURN:
                    raise SnapshotError("人类落子记录所处回合不合法")
                try:
                    if move.point is None:
                        session.apply_human_pass()
                    else:
                        session.apply_human_move(move.point)
                except IllegalMoveError as exc:
                    raise SnapshotError(f"存档中包含非法落子：{exc.reason.value}") from exc
            else:
                if move.player is not session.ai_color:
                    raise SnapshotError("AI 落子记录颜色与配置不符")
                if session.phase is not GamePhase.AI_THINKING:
                    raise SnapshotError("AI 落子记录所处回合不合法")
                try:
                    session.apply_ai_move(move)
                except IllegalMoveError as exc:
                    raise SnapshotError(f"存档中包含非法落子：{exc.reason.value}") from exc

        loser = snapshot.resign_loser
        if loser is not None:
            if session.phase is GamePhase.GAME_OVER:
                raise SnapshotError("对局已结束，无法再应用认输")
            if loser is session.human_color:
                if session.phase is not GamePhase.HUMAN_TURN:
                    raise SnapshotError("人类认输记录所处回合不合法")
                session.apply_human_resign()
            elif loser is session.ai_color:
                if session.phase is not GamePhase.AI_THINKING:
                    raise SnapshotError("AI 认输记录所处回合不合法")
                session.apply_ai_resign()
            else:
                raise SnapshotError("认输方不合法")

        for point in snapshot.dead_stones:
            if not point.is_on_board(snapshot.config.board_size):
                raise SnapshotError("存档中的死子坐标超出棋盘范围")
            if session.state.board.get(point) is None:
                raise SnapshotError("存档中的死子位置上没有棋子")

        if snapshot.result is not None and session.phase is not GamePhase.GAME_OVER:
            raise SnapshotError("存档带有胜负结果但对局尚未结束")

        if (
            snapshot.result is not None
            and session.phase is GamePhase.GAME_OVER
            and session.state.result is None
        ):
            result = snapshot.result
            if (
                result.reason not in ("score", "engine_final_score")
                or result.black_score is None
                or result.white_score is None
            ):
                raise SnapshotError("存档中的胜负结果不完整或类型不支持")
            session.finish_with_score(
                ScoreSummary(
                    black_area=result.black_score,
                    white_area=result.white_score,
                    winner=result.winner,
                    margin=result.margin,
                    source=(
                        "engine"
                        if result.reason == "engine_final_score"
                        else "local"
                    ),
                )
            )

        if require_stable and session.phase not in (
            GamePhase.HUMAN_TURN,
            GamePhase.GAME_OVER,
        ):
            raise SnapshotError("存档不是稳定阶段，无法恢复")
        return session
