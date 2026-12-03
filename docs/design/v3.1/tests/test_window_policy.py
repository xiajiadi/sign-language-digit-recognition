import unittest

from recognition_window import FrameScore, RecognitionWindow, RequestKey, State


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.window = RecognitionWindow()
        self.key = RequestKey("try-1", 1)
        self.window.start(self.key, 0)

    def frames(self, times, digit=7, confidence=0.91, key=None):
        return [
            self.window.frame(key or self.key, FrameScore(t, digit, 0.83, confidence, 0.06), t)
            for t in times
        ]

    def test_emit_only_after_stable_window_and_once(self):
        self.assertEqual(self.frames(range(0, 501, 100)), [None] * 4 + [7, None])
        self.assertEqual(self.window.state, State.CANDIDATE)

    def test_class_change_restarts_observation(self):
        self.frames([0, 100, 200])
        self.assertEqual(self.frames([300, 400, 500, 600, 700], digit=8), [None]*4+[8])

    def test_gap_restarts_observation(self):
        self.frames([0, 100, 200])
        self.assertEqual(self.frames([500, 600, 700, 800, 900]), [None]*4+[7])

    def test_stale_epoch_and_frame_do_not_emit(self):
        self.assertEqual(self.frames(range(0, 501, 100), key=RequestKey("try-1",0)), [None]*6)
        self.assertIsNone(self.window.frame(self.key, FrameScore(0, 7, 1, 1, 0), 501))
        self.assertEqual(self.window.state, State.WAITING)

    def test_low_confidence_and_non_target_never_emit(self):
        self.assertEqual(self.frames(range(0, 501, 100), confidence=0.71), [None]*6)
        self.assertEqual(self.frames(range(600, 1101, 100), digit=None), [None]*6)

    def test_cooldown_requires_continuous_release(self):
        self.frames(range(0, 401, 100))
        self.assertEqual(self.window.respond(self.key, 450, accepted=True), 7)
        self.assertEqual(self.frames(range(500, 1001, 100)), [None]*6)
        self.frames(range(1100, 1401, 100), digit=None)
        self.assertEqual(self.window.state, State.WAITING)

    def test_two_failures_enter_review(self):
        self.window.tick(3000)
        self.assertEqual(self.window.state, State.WAITING)
        self.window.tick(6000)
        self.assertEqual(self.window.state, State.REVIEW)

    def test_new_attempt_resets_failures_and_candidate(self):
        self.window.tick(3000)
        self.window.tick(6000)
        self.key = RequestKey("try-2", 2)
        self.window.start(self.key, 6100)
        self.assertEqual(self.window.failures, 0)
        self.assertEqual(self.frames(range(6100, 6501, 100)), [None]*4+[7])
        self.window.stop()
        self.assertEqual(self.window.state, State.CLOSED)


if __name__ == "__main__":
    unittest.main()
