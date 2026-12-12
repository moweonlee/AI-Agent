"""One camera owner and one explicitly selected visual target."""

from collections import deque
import glob
import logging
import math
import threading
import time

import cv2

from .focus import measure_focus
from .motion import MotionEstimator, alignment
from .reacquire import Reacquirer

LOG = logging.getLogger(__name__)


def validate_box(values):
    """Validate an x/y/width/height rectangle in normalized image coordinates."""
    if not isinstance(values, list) or len(values) != 4:
        raise ValueError("bbox must contain [x, y, width, height]")
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in values):
        raise ValueError("bbox values must be numbers")
    x, y, w, h = map(float, values)
    if not all(math.isfinite(v) for v in (x, y, w, h)):
        raise ValueError("bbox values must be finite")
    if x < 0 or y < 0 or w < 0.03 or h < 0.03 or x + w > 1.000001 or y + h > 1.000001:
        raise ValueError("bbox must be inside the image and at least 3% wide/high")
    return x, y, w, h


def new_tracker():
    factory = getattr(cv2, "TrackerCSRT_create", None)
    if factory is None:
        factory = getattr(getattr(cv2, "legacy", None), "TrackerCSRT_create", None)
    if factory is None:
        raise RuntimeError("CSRT unavailable: install Debian python3-opencv or opencv-contrib-python")
    return factory()


def resolve_device(device):
    if device != "auto":
        return device
    candidates = sorted(glob.glob("/dev/v4l/by-id/*-video-index0"))
    if len(candidates) != 1:
        raise RuntimeError("Use --device with one capture device; auto requires exactly one USB camera")
    return candidates[0]


class CameraWorker:
    def __init__(self, device="auto", width=640, height=480, fps=15):
        self.device, self.width, self.height, self.requested_fps = device, width, height, fps
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.thread = None
        self.pending = None
        self.tracker = None
        self.box = None
        self.frame = None
        self.jpeg = None
        self.last_frame_at = 0.0
        self.sequence = 0
        self.state = "starting"
        self.error = None
        self.active_device = None
        self.measured_fps = 0.0
        self.history = deque(maxlen=60)
        self.focus_box = (0.3, 0.3, 0.4, 0.4)
        self.focus_metrics = None
        self.focus_history = deque(maxlen=120)
        self.best_focus = 0.0
        self.processing_ms = 0.0
        self.capture_info = {}
        self.reconnect_count = 0
        self.motion = MotionEstimator()
        self.reacquirer = Reacquirer()

    def set_focus(self, box):
        box = validate_box(box)
        with self.lock:
            self.focus_box = box
            self.focus_metrics = None
            self.best_focus = 0.0
            self.focus_history.clear()

    def reset_focus_reference(self):
        with self.lock:
            self.best_focus = 0.0
            self.focus_history.clear()

    def _measure_focus(self, frame):
        self.focus_metrics = measure_focus(frame, self.focus_box)
        score = self.focus_metrics["score"]
        self.best_focus = max(self.best_focus, score)
        self.focus_history.append(score)

    def start(self):
        new_tracker()  # Fail early rather than advertising a nonfunctional tracker.
        self.thread = threading.Thread(target=self._run, name="camera-tracking", daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=5)

    def select(self, box):
        box = validate_box(box)
        with self.lock:
            if self.frame is None or time.monotonic() - self.last_frame_at > 2:
                raise RuntimeError("No fresh camera frame available")
            self.pending = ("select", box)

    def reset(self):
        with self.lock:
            self.pending = ("reset", None)

    def snapshot(self):
        with self.lock:
            age = time.monotonic() - self.last_frame_at if self.last_frame_at else None
            fresh = age is not None and age <= 2
            state = self.state if fresh or self.state in ("starting", "camera_error") else "stale"
            box = list(self.box) if fresh and state == "tracking" and self.box else None
            width, height = (self.frame.shape[1], self.frame.shape[0]) if self.frame is not None else (0, 0)
            target = None
            if box:
                x, y, w, h = box
                target = {"bbox_px": box, "center_x": (x + w / 2) / width,
                          "center_y": (y + h / 2) / height, "width_fraction": w / width,
                          "horizontal_error": 2 * ((x + w / 2) / width) - 1}
                target["motion"] = self.motion.summary()
                target["alignment"] = alignment(target["center_x"])
            status = {"state": state, "target": target, "frame_id": self.sequence,
                      "frame_age_seconds": round(age, 3) if age is not None else None,
                      "width": width, "height": height, "fps": round(self.measured_fps, 1),
                      "device": self.active_device, "backend": "V4L2", "tracker": "CSRT",
                      "error": self.error, "motor_control": False,
                      "processing_ms": round(self.processing_ms, 1),
                      "requested_fps": self.requested_fps, "capture": dict(self.capture_info),
                      "reconnect_count": self.reconnect_count,
                      "reacquisition": self.reacquirer.status(),
                      "focus": {"bbox": list(self.focus_box),
                                "metrics": dict(self.focus_metrics) if fresh and self.focus_metrics else None,
                                "best_score": self.best_focus if fresh else None,
                                "history": list(self.focus_history) if fresh else [],
                                "method": "variance_of_laplacian"}}
            return status, self.jpeg if fresh else None

    def _open(self):
        path = resolve_device(self.device)
        cap = cv2.VideoCapture(path, cv2.CAP_V4L2)
        if not cap.isOpened():
            cap.release()
            raise RuntimeError(f"Cannot open {path} with V4L2")
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, self.requested_fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        LOG.info("Camera opened: %s (%s)", path, cap.getBackendName())
        with self.lock:
            self.active_device = path
            fourcc = int(cap.get(cv2.CAP_PROP_FOURCC))
            self.capture_info = {"fps": round(cap.get(cv2.CAP_PROP_FPS), 1),
                                 "fourcc": "".join(chr((fourcc >> (8 * i)) & 255) for i in range(4))}
        return cap

    def _track_frame(self, frame):
        with self.lock:
            command, self.pending = self.pending, None
        if command:
            self.motion.reset()
            self.reacquirer.reset()
            self.tracker, self.box = None, None
            self.state, self.error = "idle", None
            if command[0] == "select":
                x, y, w, h = command[1]
                fh, fw = frame.shape[:2]
                box = (int(x * fw), int(y * fh), max(2, int(w * fw)), max(2, int(h * fh)))
                tracker = new_tracker()
                result = tracker.init(frame, box)
                if result is False:
                    self.state, self.error = "lost", "Tracker initialization failed"
                else:
                    self.tracker, self.box, self.state = tracker, box, "tracking"
                    self.reacquirer.remember(frame, box)
        elif self.tracker:
            ok, box = self.tracker.update(frame)
            fh, fw = frame.shape[:2]
            if ok:
                x, y, w, h = box
                ok = all(math.isfinite(v) for v in box) and w > 0 and h > 0
                ok = ok and x >= 0 and y >= 0 and x + w <= fw and y + h <= fh
            if ok:
                self.box = tuple(map(int, box))
            else:
                self.tracker, self.box, self.state = None, None, "lost"
                self.state = "searching" if self.reacquirer.template is not None else "lost"
                self.reacquirer.hits, self.reacquirer.candidate = 0, None
                LOG.info("Target lost; appearance search available=%s", self.reacquirer.template is not None)
        elif self.state == "searching":
            box = self.reacquirer.search(frame, time.monotonic())
            if box is not None:
                tracker = new_tracker()
                if tracker.init(frame, box) is not False:
                    self.tracker, self.box, self.state = tracker, box, "tracking"
                    self.motion.reset()
                    LOG.info("Target reacquired by appearance")
        elif self.state not in ("lost",):
            self.state = "idle"
        if self.state == "tracking" and self.box is not None:
            x, y, w, h = self.box
            fh, fw = frame.shape[:2]
            self.motion.update((x + w / 2) / fw, (y + h / 2) / fh, time.monotonic())
        else:
            self.motion.reset()

    def _run(self):
        cv2.setNumThreads(2)
        cap = None
        try:
            while not self.stop_event.is_set():
                try:
                    if cap is None:
                        cap = self._open()
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        raise RuntimeError("Camera frame read failed")
                    processing_start = time.monotonic()
                    with self.lock:
                        self._track_frame(frame)
                        self._measure_focus(frame)
                        now = time.monotonic()
                        self.history.append(now)
                        fps = ((len(self.history) - 1) / (now - self.history[0])) if len(self.history) > 1 else 0
                        display = frame.copy()
                        fx, fy, fw, fh = self.focus_metrics["bbox_px"]
                        cv2.rectangle(display, (fx, fy), (fx + fw, fy + fh), (255, 190, 40), 1)
                        cv2.putText(display, "FOCUS", (fx, max(12, fy - 5)),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 190, 40), 1)
                        if self.box is not None:
                            x, y, w, h = self.box
                            cv2.rectangle(display, (x, y), (x + w, y + h), (0, 230, 90), 2)
                            self._draw_motion(display)
                        cv2.putText(display, f"{self.state.upper()}  {fps:.1f} fps  CAMERA ONLY",
                                    (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 220, 255), 1)
                        encoded, jpeg = cv2.imencode(".jpg", display, [cv2.IMWRITE_JPEG_QUALITY, 80])
                        if not encoded:
                            raise RuntimeError("JPEG encoding failed")
                        self.frame, self.jpeg = frame, jpeg.tobytes()
                        self.last_frame_at, self.measured_fps = now, fps
                        self.sequence += 1
                        self.processing_ms = (time.monotonic() - processing_start) * 1000
                        self.error = None if self.state != "lost" else self.error
                except Exception as exc:
                    LOG.exception("Camera/tracker processing failed")
                    if cap:
                        cap.release()
                    cap = None
                    with self.lock:
                        self.tracker, self.box, self.pending = None, None, None
                        self.frame, self.jpeg = None, None
                        self.state, self.error = "camera_error", str(exc)
                        self.history.clear()
                        self.focus_metrics = None
                        self.best_focus = 0.0
                        self.focus_history.clear()
                        self.reconnect_count += 1
                        self.motion.reset()
                        self.reacquirer.reset()
                    self.stop_event.wait(2)
        finally:
            if cap:
                cap.release()

    def _draw_motion(self, display):
        height, width = display.shape[:2]
        info = self.motion.summary()
        points = [(int(x * width), int(y * height)) for x, y in info["trail"]]
        for previous, current in zip(points, points[1:]):
            cv2.line(display, previous, current, (0, 200, 255), 2)
        if not points:
            return
        cx, cy = points[-1]
        cv2.line(display, (width // 2, 30), (width // 2, height - 1), (140, 140, 140), 1)
        cv2.circle(display, (cx, cy), 4, (0, 230, 90), -1)
        if info["direction"] not in ("measuring", "stationary"):
            # Display 0.5 seconds of image-space motion, capped to avoid huge arrows.
            dx = max(-width * .2, min(width * .2, info["vx"] * width * .5))
            dy = max(-height * .2, min(height * .2, info["vy"] * height * .5))
            end = (max(0, min(width - 1, int(cx + dx))), max(0, min(height - 1, int(cy + dy))))
            cv2.arrowedLine(display, (cx, cy), end, (0, 200, 255), 2, tipLength=.25)
        cv2.putText(display, "MOTION: " + info["direction"], (10, height - 12),
                    cv2.FONT_HERSHEY_SIMPLEX, .5, (0, 200, 255), 1)
