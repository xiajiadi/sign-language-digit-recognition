"""Reference rules for a timed recognition candidate. No camera or model is loaded."""

from dataclasses import dataclass
from enum import Enum, auto


@dataclass(frozen=True)
class RequestKey:
    attempt_id: str
    camera_epoch: int


@dataclass(frozen=True)
class FrameScore:
    captured_ms: int
    digit: int | None
    gate: float = 0.0
    top1: float = 0.0
    top2: float = 0.0


class State(Enum):
    CLOSED = auto()
    WAITING = auto()
    OBSERVING = auto()
    CANDIDATE = auto()
    COOLDOWN = auto()
    REVIEW = auto()


class RecognitionWindow:
    def __init__(self):
        self.stop()

    def stop(self):
        self.key = None
        self.state = State.CLOSED
        self.candidate = None
        self.candidate_until = None
        self.previous_frame = None
        self.invalid_since = None
        self.failures = 0
        self._clear_observation()

    def start(self, key, now_ms):
        self.stop()
        self.key = key
        self.state = State.WAITING
        self.deadline = now_ms + 3000

    def _clear_observation(self):
        self.observed_digit = None
        self.first_ms = None
        self.streak = 0

    def _fail(self, now_ms, cool_down=False):
        self.failures += 1
        self.candidate = None
        self.candidate_until = None
        self.invalid_since = None
        self._clear_observation()
        if self.failures >= 2:
            self.state = State.REVIEW
        elif cool_down:
            self.state = State.COOLDOWN
        else:
            self.state = State.WAITING
            self.deadline = now_ms + 3000

    def tick(self, now_ms):
        if self.state in (State.WAITING, State.OBSERVING) and now_ms >= self.deadline:
            self._fail(now_ms)
        elif self.state == State.CANDIDATE and now_ms >= self.candidate_until:
            self._fail(now_ms, cool_down=True)

    def respond(self, key, now_ms, accepted):
        if key != self.key:
            return None
        self.tick(now_ms)
        if self.state != State.CANDIDATE:
            return None
        if not accepted:
            self._fail(now_ms, cool_down=True)
            return None
        digit = self.candidate
        self.candidate = None
        self.candidate_until = None
        self.failures = 0
        self.invalid_since = None
        self.state = State.COOLDOWN
        return digit

    def frame(self, key, score, now_ms):
        if key != self.key or self.state in (State.CLOSED, State.REVIEW):
            return None
        self.tick(now_ms)
        if self.state in (State.CANDIDATE, State.REVIEW):
            return None
        t = score.captured_ms
        if not 0 <= now_ms - t <= 300:
            return None
        if self.previous_frame is not None:
            gap = t - self.previous_frame
            if gap <= 0:
                return None
            if gap > 180:
                self._clear_observation()
                self.invalid_since = None
        self.previous_frame = t
        valid = (
            type(score.digit) is int
            and 0 <= score.digit <= 10
            and 0.65 <= score.gate <= 1
            and 0.80 <= score.top1 <= 1
            and 0 <= score.top2 <= score.top1
            and score.top1 - score.top2 + 1e-12 >= 0.20
        )
        if self.state == State.COOLDOWN:
            if valid:
                self.invalid_since = None
            elif self.invalid_since is None:
                self.invalid_since = t
            elif t - self.invalid_since >= 300:
                self.state = State.WAITING
                self.deadline = now_ms + 3000
            return None
        if not valid:
            self._clear_observation()
            self.state = State.WAITING
            return None
        if score.digit != self.observed_digit:
            self._clear_observation()
            self.observed_digit = score.digit
            self.first_ms = t
        self.streak += 1
        self.state = State.OBSERVING
        if self.streak < 5 or t - self.first_ms < 400:
            return None
        self.candidate = score.digit
        self.candidate_until = now_ms + 5000
        self.state = State.CANDIDATE
        return self.candidate
