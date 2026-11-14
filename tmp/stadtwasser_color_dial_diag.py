from __future__ import annotations

import math
import sys
from pathlib import Path

import cv2
import numpy as np


ROTATE_DEGREES = 6.0
ANALOG_ROIS = (
    (436, 178, 64, 64),
    (401, 258, 64, 64),
    (321, 291, 64, 64),
    (219, 259, 64, 64),
)


def aligned(image: np.ndarray) -> np.ndarray:
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), ROTATE_DEGREES, 1.0)
    return cv2.warpAffine(image, matrix, (width, height), borderValue=(255, 255, 255))


def dial(crop: np.ndarray) -> tuple[float, int, float]:
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    low = cv2.inRange(hsv, np.array([0, 55, 35]), np.array([22, 255, 255]))
    high = cv2.inRange(hsv, np.array([165, 55, 35]), np.array([179, 255, 255]))
    mask = cv2.bitwise_or(low, high)
    ys, xs = np.nonzero(mask)
    cx = cy = 31.5
    dx = xs.astype(np.float64) - cx
    dy = ys.astype(np.float64) - cy
    distance = np.hypot(dx, dy)
    keep = distance >= 8
    dx, dy, distance = dx[keep], dy[keep], distance[keep]
    if len(dx) < 5:
        return math.nan, len(dx), 0.0
    weights = distance**3
    vx = float(np.average(dx, weights=weights))
    vy = float(np.average(dy, weights=weights))
    clockwise_from_top = math.atan2(vx, -vy) % (2 * math.pi)
    value = clockwise_from_top / (2 * math.pi) * 10.0
    coherence = math.hypot(vx, vy) / max(float(np.average(distance, weights=weights)), 1e-9)
    return value, len(dx), coherence


def main() -> None:
    for name in sys.argv[1:]:
        image = cv2.imread(name)
        if image is None:
            raise RuntimeError(f"could not read {name}")
        image = aligned(image)
        values = []
        for x, y, width, height in ANALOG_ROIS:
            values.append(dial(image[y : y + height, x : x + width]))
        print(Path(name).name, " ".join(f"{v:.3f}/{n}/{c:.2f}" for v, n, c in values))


if __name__ == "__main__":
    main()
