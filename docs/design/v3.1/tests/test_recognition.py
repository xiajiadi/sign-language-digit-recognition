from dataclasses import replace
import unittest

from recognition import RecognitionFlow, StageResult
from recognition_window import State


class RecognitionContractTests(unittest.TestCase):
    def setUp(self):
        self.flow = RecognitionFlow("Session1")
        self.flow.select_model("Model1")
        self.flow.next_attempt("Attempt1")
        self.flow.open_camera(0, opted_in=True)

    def result(self, t, *, digit=7, reason=None):
        frame = self.flow.capture(t)
        return StageResult(frame, t+12, digit=digit, gate=.91, top1=.94, top2=.08, reason=reason)

    def candidate(self, start=0, digit=7):
        events = []
        for t in range(start, start+401, 100):
            result = self.result(t, digit=digit)
            events.append(self.flow.complete(result, t+18))
        self.assertEqual(events[:-1], [None]*4)
        self.assertEqual(events[-1].digit, digit)
        return events[-1]

    def test_candidate_carries_three_distinct_clock_points(self):
        event = self.candidate(digit=0)
        receipt = self.flow.receive(event, 430)
        self.assertEqual((event.t_mono_ms, event.infer_done_mono_ms, receipt.ui_received_mono_ms),
                         (400, 412, 430))
        self.assertEqual(event.frame_seq, 5)
        self.assertEqual(event.key.session_id, "Session1")
        self.assertEqual(event.key.model_id, "Model1")
        self.assertEqual(self.flow.answer_candidate("Attempt1", "Nonce1", event.event_id, accept=True, now_ms=435), 0)

    def test_3_1_rejection_keeps_source_context(self):
        result = replace(self.result(100, reason="INVALID_FRAME"), infer_done_mono_ms=None)
        event = self.flow.complete(result, 123)
        self.assertEqual(event.key, result.frame.key)
        self.assertEqual(event.frame_seq, result.frame.frame_seq)
        self.assertEqual(event.t_mono_ms, 100)
        self.assertEqual(event.reason, "INVALID_FRAME")
        self.assertIsNone(event.infer_done_mono_ms)
        self.assertIsNone(event.digit)

    def test_late_after_cut_is_discarded(self):
        old = self.result(100)
        self.flow.next_attempt("Attempt2")
        self.flow.open_camera(120, opted_in=True)
        self.assertIsNone(self.flow.complete(old, 130))
        self.assertTrue(self.flow.request.key.attempt_id == "Attempt2")

    def test_close_invalidates_both_result_and_drawn_candidate(self):
        event = self.candidate()
        self.flow.receive(event, 420)
        pending = self.result(450)
        self.flow.close_camera()
        self.assertIsNone(self.flow.complete(pending, 480))
        with self.assertRaises(ValueError):
            self.flow.answer_candidate("Attempt1", "Nonce1", event.event_id, accept=True, now_ms=480)
        self.assertEqual(self.flow.math("Attempt1", "Math1", "correct"), "correct")

    def test_pause_resume_keeps_camera_closed_and_rejects_old_epoch(self):
        pending = self.result(100)
        self.flow.pause()
        self.assertIsNone(self.flow.open_camera(110, opted_in=True))
        self.flow.resume()
        self.assertIsNone(self.flow.capture(125))
        reopened = self.flow.open_camera(135, opted_in=True)
        self.assertGreater(reopened.key.camera_epoch, pending.frame.key.camera_epoch)
        self.assertIsNone(self.flow.complete(pending, 150))

    def test_model_switch_invalidates_every_inflight_frame(self):
        old = self.result(100)
        self.flow.select_model("Model2")
        self.assertIsNone(self.flow.capture(115))
        self.assertEqual(self.flow.open_camera(132, opted_in=True).key.model_id, "Model2")
        self.assertIsNone(self.flow.complete(old, 150))

    def test_out_of_order_and_duplicate_results_discarded(self):
        r1, r2 = self.result(100), self.result(110)
        self.flow.complete(r2, 124)
        self.assertIsNone(self.flow.complete(r1, 125))
        self.assertIsNone(self.flow.complete(r2, 127))
        self.assertEqual(self.flow.window.streak, 1)

    def test_modified_frame_context_and_stale_time_are_rejected(self):
        r = self.result(100)
        self.assertIsNone(self.flow.complete(replace(r, frame=replace(r.frame, t_mono_ms=110)), 130))
        self.assertIsNone(self.flow.complete(r, 402))
        self.assertEqual(self.flow.window.streak, 0)

    def test_wait_timeout_enters_manual_review(self):
        self.assertEqual(self.flow.tick(3000).reason, "TIMEOUT")
        self.assertEqual(self.flow.tick(6000).reason, "REVIEW_REQUIRED")
        self.assertEqual(self.flow.window.state, State.REVIEW)

    def test_late_ui_reception_and_duplicate_ui_events(self):
        event = self.candidate()
        self.assertIsNone(self.flow.receive(event, event.valid_until_mono_ms))
        self.assertIsNotNone(self.flow.receive(event, 430))
        self.assertIsNone(self.flow.receive(event, 431))
        expired = self.flow.tick(event.valid_until_mono_ms)
        self.assertEqual(expired.reason, "CANDIDATE_EXPIRED")

    def test_confirmation_is_idempotent_and_conflicting_retry_fails(self):
        event = self.candidate()
        self.flow.receive(event, 434)
        self.assertEqual(self.flow.answer_candidate("Attempt1", "Tap", event.event_id, accept=True, now_ms=435), 7)
        self.assertEqual(self.flow.answer_candidate("Attempt1", "Tap", event.event_id, accept=True, now_ms=437), 7)
        with self.assertRaises(ValueError):
            self.flow.answer_candidate("Attempt1", "Tap", event.event_id, accept=False, now_ms=437)

    def test_math_and_teacher_sign_conclusions_are_independent(self):
        self.flow.close_camera()
        self.flow.math("Attempt1", "Math", "correct")
        with self.assertRaises(PermissionError):
            self.flow.teacher_review("Attempt1", "Review", "sign", 7, assigned_teacher=False)
        self.flow.teacher_review("Attempt1", "Review", "sign", "unobserved", assigned_teacher=True)
        self.assertEqual(self.flow.attempts["Attempt1"]["math"], "correct")
        self.assertEqual(self.flow.attempts["Attempt1"]["sign"], ("teacher_confirmed", "unobserved"))

    def test_end_clears_default_runtime_store(self):
        self.candidate()
        self.flow.end()
        self.assertEqual((self.flow.attempts, self.flow.events, self.flow.pending), ({}, {}, {}))
        self.assertIsNone(self.flow.open_camera(999, opted_in=True))
