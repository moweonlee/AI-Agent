"""Image-space motion and alignment cues; never robot movement commands."""

from collections import deque
import math


class MotionEstimator:
    def __init__(self, window_seconds=0.7, threshold=0.025):
        self.window_seconds = window_seconds
        self.threshold = threshold
        self.points = deque(maxlen=90)

    def reset(self):
        self.points.clear()

    def update(self, center_x, center_y, now):
        if not all(math.isfinite(v) for v in (center_x, center_y, now)):
            raise ValueError("Motion samples must be finite")
        if self.points and (now <= self.points[-1][0] or now - self.points[-1][0] > 1.0):
            self.reset()
        self.points.append((now, center_x, center_y))
        while self.points and now - self.points[0][0] > 3:
            self.points.popleft()

    def summary(self):
        trail = [[round(x, 4), round(y, 4)] for _, x, y in self.points]
        result = {"direction": "measuring", "vx": None, "vy": None,
                  "speed": None, "trail": trail, "units": "image_fraction_per_second"}
        if not self.points:
            return result
        samples = [p for p in self.points if self.points[-1][0] - p[0] <= self.window_seconds]
        if len(samples) < 3 or samples[-1][0] - samples[0][0] < 0.2:
            return result
        # Relative timestamps avoid cancellation with large monotonic timestamps.
        samples = [(t - samples[0][0], x, y) for t, x, y in samples]
        mean_t = sum(t for t, _, _ in samples) / len(samples)
        mean_x = sum(x for _, x, _ in samples) / len(samples)
        mean_y = sum(y for _, _, y in samples) / len(samples)
        denominator = sum((t - mean_t) ** 2 for t, _, _ in samples)
        vx = sum((t - mean_t) * (x - mean_x) for t, x, _ in samples) / denominator
        vy = sum((t - mean_t) * (y - mean_y) for t, _, y in samples) / denominator
        horizontal = "right" if vx > self.threshold else "left" if vx < -self.threshold else ""
        vertical = "down" if vy > self.threshold else "up" if vy < -self.threshold else ""
        direction = "_".join(p for p in (vertical, horizontal) if p) or "stationary"
        result.update(direction=direction, vx=round(vx, 4), vy=round(vy, 4),
                      speed=round(math.hypot(vx, vy), 4))
        return result


def alignment(center_x, deadband=0.12):
    error = 2 * center_x - 1
    return {"horizontal": "left" if error < -deadband else "right" if error > deadband else "aligned",
            "horizontal_error": round(error, 4), "deadband": deadband,
            "forward_allowed": False, "motor_control": False}
