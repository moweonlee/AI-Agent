"""Camera-free validation; never imports robot motor controls."""

import math
import time
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from jarvis_wheels.vision.tracking import CameraWorker, validate_box
from jarvis_wheels.vision.web import create_app
from jarvis_wheels.vision.focus import measure_focus
from jarvis_wheels.vision.motion import MotionEstimator, alignment
from jarvis_wheels.vision.reacquire import Reacquirer


class ReacquisitionTests(unittest.TestCase):
    def setUp(self):
        self.texture = np.random.default_rng(24).integers(20, 240, (60, 40, 3), dtype=np.uint8)
        self.original = self.scene(30)
        self.finder = Reacquirer()
        self.finder.remember(self.original, (30, 70, 40, 60))

    def scene(self, x, duplicate=False):
        frame = np.zeros((240, 320, 3), np.uint8)
        frame[70:130, x:x+40] = self.texture
        if duplicate:
            frame[70:130, 230:270] = self.texture
        return frame

    def test_absent_then_reappears_elsewhere_requires_confirmation(self):
        self.assertIsNone(self.finder.search(np.zeros_like(self.original), 10))
        for t in [11, 11.4]:
            self.assertIsNone(self.finder.search(self.scene(160), t))
        box = self.finder.search(self.scene(160), 11.8)
        self.assertEqual(box, (160, 70, 40, 60))
        self.assertEqual(self.finder.count, 1)

    def test_identical_candidates_are_rejected(self):
        for t in [10, 10.4, 10.8, 11.2]:
            self.assertIsNone(self.finder.search(self.scene(80, True), t))
        self.assertEqual(self.finder.reason, 'ambiguous')
        self.assertEqual(self.finder.hits, 0)

    def test_reset_cancels_and_flat_selection_is_disabled(self):
        self.finder.reset()
        self.assertIsNone(self.finder.search(self.original, 10))
        self.finder.remember(np.zeros_like(self.original), (30, 70, 40, 60))
        self.assertEqual(self.finder.reason, 'insufficient_texture')

    def test_lost_confirmation_resets_on_absence(self):
        self.finder.search(self.scene(160), 10)
        self.assertEqual(self.finder.hits, 1)
        self.finder.search(np.zeros_like(self.original), 10.4)
        self.assertEqual(self.finder.hits, 0)

    def test_worker_reacquires_and_reset_cancels_search(self):
        worker = CameraWorker()
        worker.frame = self.original
        worker.last_frame_at = time.monotonic()
        worker.select([30/320, 70/240, 40/320, 60/240])
        worker._track_frame(self.original)
        worker._track_frame(np.zeros_like(self.original))
        self.assertEqual(worker.state, 'searching')
        self.assertEqual(list(worker.motion.points), [])
        with patch('jarvis_wheels.vision.tracking.time.monotonic', side_effect=[10, 10.4, 10.8, 10.81]):
            for _ in range(3):
                worker._track_frame(self.scene(160))
        self.assertEqual(worker.state, 'tracking')
        self.assertEqual(worker.box, (160, 70, 40, 60))
        worker.reset()
        worker._track_frame(self.original)
        self.assertEqual(worker.state, 'idle')
        self.assertIsNone(worker.reacquirer.template)


class MotionTests(unittest.TestCase):
    def test_position_and_motion_are_distinct(self):
        motion = MotionEstimator()
        for t in [0, .11, .25, .4, .6]:
            motion.update(.85 - .1*t, .5 - .08*t, 1000+t)
        result = motion.summary()
        self.assertEqual(result['direction'], 'up_left')
        self.assertAlmostEqual(result['vx'], -.1)
        self.assertAlmostEqual(result['vy'], -.08)
        self.assertEqual(alignment(.79)['horizontal'], 'right')
        self.assertFalse(alignment(.79)['forward_allowed'])

    def test_stationary_jitter_and_gap(self):
        motion = MotionEstimator()
        for i in range(6):
            motion.update(.5 + (i % 2)*.001, .5, 100+i*.1)
        self.assertEqual(motion.summary()['direction'], 'stationary')
        motion.update(.8, .5, 103)
        self.assertEqual(motion.summary()['direction'], 'measuring')
        self.assertEqual(len(motion.summary()['trail']), 1)
        motion.reset()
        self.assertEqual(motion.summary()['trail'], [])

    def test_trail_is_limited_to_three_seconds(self):
        motion = MotionEstimator()
        for i in range(51):
            motion.update(.1+i*.01, .5, 100+i*.1)
        self.assertEqual(motion.summary()['direction'], 'right')
        self.assertLessEqual(len(motion.summary()['trail']), 31)


class VisionTests(unittest.TestCase):
    def setUp(self):
        self.camera = CameraWorker()
        self.client = create_app(self.camera).test_client()

    def test_rejects_invalid_regions(self):
        for box in [None, [], [0, 0, 0, 1], [-0.1, 0, 0.2, 0.2],
                    [0.9, 0, 0.2, 0.2], [0, 0, math.nan, 0.2], [False, 0, 0.2, 0.2]]:
            with self.subTest(box=box):
                with self.assertRaises(ValueError):
                    validate_box(box)
                self.assertEqual(self.client.post('/api/target', json={'bbox': box}).status_code, 400)

    def test_selection_requires_live_camera(self):
        r = self.client.post('/api/target', json={'bbox': [0.1, 0.1, 0.3, 0.4]})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.client.get('/frame.jpg').status_code, 503)

    def test_stale_frames_do_not_expose_old_target(self):
        self.camera.frame = np.zeros((240, 320, 3), np.uint8)
        self.camera.last_frame_at = time.monotonic() - 3
        self.camera.state = 'tracking'
        self.camera.box = (10, 10, 80, 100)
        self.camera.jpeg = b'old-frame'
        status, frame = self.camera.snapshot()
        self.assertEqual(status['state'], 'stale')
        self.assertIsNone(status['target'])
        self.assertIsNone(frame)

    def test_real_csrt_follows_a_moving_textured_region(self):
        rng = np.random.default_rng(42)
        texture = rng.integers(20, 255, (70, 60, 3), dtype=np.uint8)
        def make_frame(x):
            frame = np.zeros((240, 320, 3), np.uint8)
            frame[80:150, x:x + 60] = texture
            return frame
        cv2.setNumThreads(2)
        self.camera.frame = make_frame(80)
        self.camera.last_frame_at = time.monotonic()
        self.camera.select([80/320, 80/240, 60/320, 70/240])
        self.camera._track_frame(make_frame(80))
        for x in range(83, 111, 3):
            self.camera._track_frame(make_frame(x))
            self.assertEqual(self.camera.state, 'tracking')
            self.assertLess(abs(self.camera.box[0] - x), 12)
        self.camera._track_frame(np.zeros((240, 320, 3), np.uint8))
        self.assertEqual(self.camera.state, 'searching')
        self.assertIsNone(self.camera.box)
        self.assertIsNone(self.camera.tracker)

    def test_reset_and_api_coordinates(self):
        self.camera.frame = np.zeros((240, 320, 3), np.uint8)
        self.camera.last_frame_at = time.monotonic()
        self.camera.state = 'tracking'
        self.camera.box = (80, 60, 160, 120)
        status = self.client.get('/api/status').get_json()
        self.assertAlmostEqual(status['target']['center_x'], 0.5)
        self.assertEqual(status['target']['horizontal_error'], 0)
        self.assertFalse(status['motor_control'])
        self.assertEqual(self.client.post('/api/reset').status_code, 202)
        self.camera._track_frame(self.camera.frame)
        self.assertEqual(self.camera.state, 'idle')
        self.assertIsNone(self.camera.box)

    def test_focus_score_decreases_when_same_image_is_blurred(self):
        rng = np.random.default_rng(7)
        sharp = rng.integers(20, 230, (160, 240, 3), dtype=np.uint8)
        blurred = cv2.GaussianBlur(sharp, (15, 15), 3)
        box = [0.2, 0.2, 0.5, 0.5]
        sharp_result = measure_focus(sharp, box)
        blurred_result = measure_focus(blurred, box)
        self.assertGreater(sharp_result['score'], blurred_result['score'] * 5)
        self.assertEqual(sharp_result['bbox_px'], [48, 32, 120, 80])

    def test_focus_api_does_not_replace_tracking_target(self):
        self.camera.state = 'tracking'
        self.camera.box = (20, 20, 80, 100)
        self.camera.focus_history.extend([2, 4, 8])
        self.camera.best_focus = 8
        self.assertEqual(self.client.post('/api/focus', json={'bbox': [.1, .1, .4, .5]}).status_code, 202)
        self.assertEqual(self.camera.box, (20, 20, 80, 100))
        self.assertEqual(self.camera.state, 'tracking')
        self.assertEqual(self.camera.best_focus, 0)
        self.assertEqual(list(self.camera.focus_history), [])
        self.assertEqual(self.client.post('/api/focus', json={'bbox': [1, 1, .4, .5]}).status_code, 400)

    def test_focus_stale_values_are_not_exposed(self):
        self.camera.frame = np.zeros((160, 240, 3), dtype=np.uint8)
        self.camera._measure_focus(self.camera.frame)
        self.camera.last_frame_at = time.monotonic() - 3
        status, _ = self.camera.snapshot()
        self.assertIsNone(status['focus']['metrics'])
        self.assertIsNone(status['focus']['best_score'])
        self.assertEqual(status['focus']['history'], [])

    def test_focus_reference_reset_preserves_selected_region(self):
        self.camera.set_focus([.1, .1, .4, .5])
        self.camera._measure_focus(np.zeros((160, 240, 3), dtype=np.uint8))
        self.assertEqual(self.client.post('/api/focus/reset').status_code, 202)
        self.assertEqual(self.camera.focus_box, (.1, .1, .4, .5))
        self.assertEqual(list(self.camera.focus_history), [])


if __name__ == '__main__':
    unittest.main()
