"""Relative focus measurements, not a universal image-quality classifier."""
import cv2


def measure_focus(frame, normalized_box):
    height, width = frame.shape[:2]
    x, y, w, h = normalized_box
    left, top = int(x * width), int(y * height)
    right, bottom = min(width, int((x + w) * width)), min(height, int((y + h) * height))
    roi = frame[top:bottom, left:right]
    if roi.size == 0:
        raise ValueError("Focus region contains no pixels")
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    return {"score": round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 2),
            "brightness": round(float(gray.mean()), 1), "contrast": round(float(gray.std()), 1),
            "dark_percent": round(float((gray <= 5).mean() * 100), 1),
            "bright_percent": round(float((gray >= 250).mean() * 100), 1),
            "bbox_px": [left, top, right - left, bottom - top]}
