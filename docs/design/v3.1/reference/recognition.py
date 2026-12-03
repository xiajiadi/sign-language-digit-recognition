"""One local recognition authority, with memory-only frames and event receipts."""
from __future__ import annotations

from dataclasses import dataclass

from recognition_window import FrameScore, RecognitionWindow, State

MAX_FRAME_AGE_MS = 300
STATUS_TTL_MS = 500
QUALITY_REASONS = {"LOW_QUALITY", "NO_HAND_OR_OUTSIDE", "INVALID_FRAME", "CLASSIFIER_UNAVAILABLE"}


@dataclass(frozen=True)
class RequestKey:
    session_id: str
    attempt_id: str
    camera_epoch: int
    model_id: str


@dataclass(frozen=True)
class RecognitionRequest:
    key: RequestKey
    started_mono_ms: int
    deadline_mono_ms: int
    mode: str = "gesture"


@dataclass(frozen=True)
class Frame:
    key: RequestKey
    frame_seq: int
    t_mono_ms: int


@dataclass(frozen=True)
class StageResult:
    frame: Frame
    infer_done_mono_ms: int | None
    digit: int | None = None
    gate: float = 0.0
    top1: float = 0.0
    top2: float = 0.0
    reason: str | None = None


@dataclass(frozen=True)
class RecognitionEvent:
    event_id: int
    key: RequestKey
    kind: str
    frame_seq: int | None
    t_mono_ms: int | None
    infer_done_mono_ms: int | None
    emitted_mono_ms: int
    valid_until_mono_ms: int
    digit: int | None = None
    reason: str | None = None


@dataclass(frozen=True)
class UiReceipt:
    event: RecognitionEvent
    ui_received_mono_ms: int


class RecognitionFlow:
    """The application serializes mutations on its session controller thread."""

    def __init__(self, session_id: str):
        if not session_id:
            raise ValueError("Session ID is required")
        self.session_id = session_id
        self.attempt_id = None
        self.camera_epoch = 0
        self.model_id = None
        self.request = None
        self.pause_active = False
        self.ended = False
        self.window = RecognitionWindow()
        self.pending: dict[int, Frame] = {}
        self.events: dict[int, RecognitionEvent] = {}
        self.shown: dict[int, UiReceipt] = {}
        self.frame_seq = 0
        self.last_result_seq = 0
        self.next_event_id = 1
        self.last_ui_event_id = 0
        self.attempts: dict[str, dict] = {}
        self.receipts: dict[tuple[str, str, str], object] = {}

    def _invalidate(self):
        self.camera_epoch += 1
        self.request = None
        self.pending.clear()
        self.events.clear()
        self.shown.clear()
        self.window.stop()
        self.frame_seq = self.last_result_seq = 0

    def select_model(self, model_id: str | None):
        self._invalidate()
        self.model_id = model_id

    def next_attempt(self, attempt_id: str):
        if self.ended or self.pause_active or not attempt_id or attempt_id in self.attempts:
            raise ValueError("A new unique attempt requires an active session")
        self._invalidate()
        self.attempt_id = attempt_id
        self.attempts[attempt_id] = {"math": None, "sign": None, "reviews": []}

    def open_camera(self, now_ms: int, *, opted_in: bool) -> RecognitionRequest | None:
        if self.ended or self.pause_active or not opted_in or self.attempt_id is None or not self.model_id:
            return None
        self._invalidate()
        key = RequestKey(self.session_id, self.attempt_id, self.camera_epoch, self.model_id)
        self.request = RecognitionRequest(key, now_ms, now_ms + 3000)
        self.window.start(key, now_ms)
        return self.request

    def close_camera(self):
        self._invalidate()

    def pause(self):
        self.pause_active = True
        self._invalidate()

    def resume(self):
        if self.ended:
            raise ValueError("Ended sessions cannot resume")
        self.pause_active = False
        self._invalidate()

    def end(self):
        self._invalidate()
        self.ended = True
        self.attempts.clear()
        self.receipts.clear()

    def capture(self, now_ms: int) -> Frame | None:
        if not self.request or now_ms < self.request.started_mono_ms:
            return None
        self.frame_seq += 1
        frame = Frame(self.request.key, self.frame_seq, now_ms)
        self.pending = {i: f for i, f in self.pending.items()
                        if now_ms - f.t_mono_ms <= MAX_FRAME_AGE_MS}
        self.pending[frame.frame_seq] = frame
        # The real dispatcher has one in-flight frame and one latest-frame slot.
        # A small bounded registry also supports injecting out-of-order results in tests.
        while len(self.pending) > 8:
            del self.pending[min(self.pending)]
        return frame

    def _event(self, *, now_ms: int, kind: str, reason: str | None = None,
               result: StageResult | None = None, digit: int | None = None) -> RecognitionEvent:
        frame = result.frame if result is not None else None
        expires = self.window.candidate_until if kind == "candidate" else now_ms + STATUS_TTL_MS
        event = RecognitionEvent(self.next_event_id, self.request.key, kind,
                                 frame.frame_seq if frame else None, frame.t_mono_ms if frame else None,
                                 result.infer_done_mono_ms if result else None, now_ms, expires, digit, reason)
        self.next_event_id += 1
        self.events = {i: e for i, e in self.events.items() if now_ms < e.valid_until_mono_ms}
        self.shown = {i: receipt for i, receipt in self.shown.items()
                      if now_ms < receipt.event.valid_until_mono_ms}
        self.events[event.event_id] = event
        return event

    def tick(self, now_ms: int) -> RecognitionEvent | None:
        if not self.request:
            return None
        previous = self.window.state
        failures = self.window.failures
        self.window.tick(now_ms)
        if self.window.failures != failures:
            self.shown.clear()
            code = ("REVIEW_REQUIRED" if self.window.state == State.REVIEW
                    else "CANDIDATE_EXPIRED" if previous == State.CANDIDATE else "TIMEOUT")
            return self._event(now_ms=now_ms, kind="status", reason=code)
        return None

    def complete(self, result: StageResult, now_ms: int) -> RecognitionEvent | None:
        frame = result.frame
        completed = result.infer_done_mono_ms
        if (not self.request or frame.key != self.request.key
                or frame.frame_seq <= self.last_result_seq or self.pending.get(frame.frame_seq) != frame
                or not frame.t_mono_ms <= now_ms
                or completed is None and result.reason is None
                or completed is not None and not frame.t_mono_ms <= completed <= now_ms
                or now_ms - frame.t_mono_ms > MAX_FRAME_AGE_MS):
            return None
        timeout = self.tick(now_ms)
        self.last_result_seq = frame.frame_seq
        self.pending = {i: f for i, f in self.pending.items() if i > frame.frame_seq}
        if timeout or self.window.state in {State.CANDIDATE, State.REVIEW}:
            return timeout
        if result.reason is not None:
            if result.reason not in QUALITY_REASONS:
                raise ValueError("Unrecognized quality status")
            score = FrameScore(frame.t_mono_ms, None)
        else:
            score = FrameScore(frame.t_mono_ms, result.digit, result.gate, result.top1, result.top2)
        digit = self.window.frame(frame.key, score, now_ms)
        if digit is not None:
            return self._event(now_ms=now_ms, kind="candidate", result=result, digit=digit)
        if result.reason:
            return self._event(now_ms=now_ms, kind="status", reason=result.reason, result=result)
        return None

    def receive(self, event: RecognitionEvent, ui_received_mono_ms: int) -> UiReceipt | None:
        if (not self.request or self.request.key != event.key or self.events.get(event.event_id) != event
                or event.event_id <= self.last_ui_event_id
                or not event.emitted_mono_ms <= ui_received_mono_ms < event.valid_until_mono_ms):
            return None
        if event.kind == "candidate" and self.window.state != State.CANDIDATE:
            return None
        self.last_ui_event_id = event.event_id
        result = UiReceipt(event, ui_received_mono_ms)
        if event.kind == "candidate":
            self.shown[event.event_id] = result
        return result

    def _current(self, attempt_id: str) -> dict:
        if self.ended or self.pause_active or attempt_id != self.attempt_id or attempt_id is None:
            raise ValueError("Inactive or stale attempt")
        return self.attempts[attempt_id]

    def _once(self, attempt_id, operation, nonce, payload, write):
        self._current(attempt_id)
        if not nonce:
            raise ValueError("Submission requires an idempotency key")
        key = (attempt_id, operation, nonce)
        existing = self.receipts.get(key)
        if existing is not None:
            old_payload, receipt = existing
            if old_payload != payload:
                raise ValueError("Conflicting retry")
            return receipt
        receipt = write()
        self.receipts[key] = (payload, receipt)
        return receipt

    def math(self, attempt_id: str, nonce: str, result: str):
        if result not in {"correct", "incorrect", "unobserved", "skipped"}:
            raise ValueError("Invalid math result")
        def write():
            row = self._current(attempt_id)
            if row["math"] is not None:
                raise ValueError("Math result already submitted")
            row["math"] = result
            return result
        return self._once(attempt_id, "math", nonce, result, write)

    def answer_candidate(self, attempt_id: str, nonce: str, event_id: int, *, accept: bool, now_ms: int):
        def write():
            receipt = self.shown.get(event_id)
            if not receipt or not self.request or receipt.event.key != self.request.key:
                raise ValueError("Candidate is stale or was never shown")
            if not receipt.ui_received_mono_ms <= now_ms < receipt.event.valid_until_mono_ms:
                raise ValueError("Candidate has expired")
            row = self._current(attempt_id)
            if accept and row["sign"] is not None:
                raise ValueError("Sign result already submitted")
            digit = self.window.respond(self.request.key, now_ms, accept)
            self.shown.clear()
            if accept and digit is None:
                raise ValueError("No active candidate")
            if accept:
                row["sign"] = ("learner_confirmed_candidate", digit)
            return digit
        return self._once(attempt_id, "candidate", nonce, (event_id, accept), write)

    def teacher_review(self, attempt_id: str, nonce: str, criterion: str, result, *,
                       assigned_teacher: bool):
        if not assigned_teacher:
            raise PermissionError("The assigned teacher must confirm")
        if ((criterion == "math" and result not in {"correct", "incorrect", "unobserved", "skipped"})
                or (criterion == "sign" and not (result == "unobserved" or type(result) is int and 0 <= result <= 10))
                or criterion not in {"math", "sign"}):
            raise ValueError("Invalid review criterion or result")
        def write():
            row = self._current(attempt_id)
            row["reviews"].append((criterion, result))
            row[criterion] = result if criterion == "math" else ("teacher_confirmed", result)
            if criterion == "sign":
                self._invalidate()
            return criterion, result
        return self._once(attempt_id, "review", nonce, (criterion, result), write)
