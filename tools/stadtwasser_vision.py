#!/usr/bin/env python3
"""10-second VM vision and validation service for the Lanz city-water meter.

The ESP32 at 10.1.20.191 is used only as a camera.  This service performs the
same TFLite ROI recognition on a Debian host, rejects implausible image reads,
and publishes only a temporally confirmed, monotonic city-water value to MQTT.
It intentionally has no Brunnen, pool, or garden inputs.
"""

from __future__ import annotations

import json
import logging
import math
import os
import signal
import sys
import time
import urllib.request
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import paho.mqtt.client as mqtt
from tflite_runtime.interpreter import Interpreter


LOG = logging.getLogger("stadtwasser-vision")

ESP_CAPTURE_URL = os.environ.get(
    "STADTWASSER_CAPTURE_URL", "http://10.1.20.191/capture_with_flashlight"
)
CAPTURE_INTERVAL_S = float(os.environ.get("STADTWASSER_CAPTURE_INTERVAL_S", "10"))
CAPTURE_TIMEOUT_S = float(os.environ.get("STADTWASSER_CAPTURE_TIMEOUT_S", "18"))
CAPTURE_FAILURE_MAX_BACKOFF_S = float(
    os.environ.get("STADTWASSER_CAPTURE_FAILURE_MAX_BACKOFF_S", "300")
)
INITIAL_M3 = float(os.environ.get("STADTWASSER_INITIAL_M3", "63.3243"))
MAX_RATE_M3_MIN = float(os.environ.get("STADTWASSER_MAX_RATE_M3_MIN", "0.04"))
NEGATIVE_TOLERANCE_M3 = float(os.environ.get("STADTWASSER_NEGATIVE_TOLERANCE_M3", "0.005"))
MIN_CONFIDENCE = float(os.environ.get("STADTWASSER_MIN_CONFIDENCE", "0.45"))
STALE_AFTER_S = int(os.environ.get("STADTWASSER_STALE_AFTER_S", "600"))
PROBLEM_AFTER_REJECTIONS = int(
    os.environ.get("STADTWASSER_PROBLEM_AFTER_REJECTIONS", "60")
)
RESYNC_AFTER_S = int(os.environ.get("STADTWASSER_RESYNC_AFTER_S", "1800"))
RESYNC_WINDOW_S = int(os.environ.get("STADTWASSER_RESYNC_WINDOW_S", "600"))
RESYNC_MIN_SAMPLES = int(os.environ.get("STADTWASSER_RESYNC_MIN_SAMPLES", "12"))
RESYNC_TOLERANCE_M3 = float(
    os.environ.get("STADTWASSER_RESYNC_TOLERANCE_M3", "0.015")
)
RESYNC_MAX_DELTA_M3 = float(
    os.environ.get("STADTWASSER_RESYNC_MAX_DELTA_M3", "5.0")
)
RESYNC_BASE_ALLOWANCE_L = float(
    os.environ.get("STADTWASSER_RESYNC_BASE_ALLOWANCE_L", "200")
)
RESYNC_AVG_ALLOWANCE_L_H = float(
    os.environ.get("STADTWASSER_RESYNC_AVG_ALLOWANCE_L_H", "75")
)
CONFIRM_MAX_GAP_S = CAPTURE_INTERVAL_S * 2.5
EVIDENCE_INTERVAL_S = 300
EVIDENCE_MAX_RECORDS = 576

MQTT_HOST = os.environ.get("STADTWASSER_MQTT_HOST", "mqtt.esrv.center")
MQTT_PORT = int(os.environ.get("STADTWASSER_MQTT_PORT", "1883"))
MQTT_USER = os.environ.get("STADTWASSER_MQTT_USER", "")
MQTT_PASSWORD = os.environ.get("STADTWASSER_MQTT_PASSWORD", "")
MQTT_BASE = os.environ.get("STADTWASSER_MQTT_BASE", "stadtwasser/vision")

BASE_DIR = Path(os.environ.get("STADTWASSER_BASE_DIR", "/opt/stadtwasser-vision"))
STATE_PATH = Path(
    os.environ.get("STADTWASSER_STATE_PATH", "/var/lib/stadtwasser-vision/state.json")
)
DEBUG_DIR = Path(
    os.environ.get("STADTWASSER_DEBUG_DIR", "/var/lib/stadtwasser-vision/debug")
)
REGISTRATION_REFERENCE = Path(
    os.environ.get(
        "STADTWASSER_REGISTRATION_REFERENCE", str(BASE_DIR / "reference.jpg")
    )
)
REGISTRATION_MIN_SCORE = float(
    os.environ.get("STADTWASSER_REGISTRATION_MIN_SCORE", "0.85")
)
REGISTRATION_MAX_SHIFT_PX = float(
    os.environ.get("STADTWASSER_REGISTRATION_MAX_SHIFT_PX", "32")
)
REGISTRATION_MAX_ROTATE_DEGREES = float(
    os.environ.get("STADTWASSER_REGISTRATION_MAX_ROTATE_DEGREES", "3")
)
DIGIT_MODEL = Path(
    os.environ.get(
        "STADTWASSER_DIGIT_MODEL", str(BASE_DIR / "models/dig-cont_0712_s3_q.tflite")
    )
)
ANALOG_MODEL = Path(
    os.environ.get(
        "STADTWASSER_ANALOG_MODEL", str(BASE_DIR / "models/ana-cont_1500_s2_q.tflite")
    )
)

ROTATE_DEGREES = 6.0  # OpenCV sign matching ESP InitialRotate=-6.0
DIGIT_ROIS = (
    (251, 92, 24, 40),
    (287, 90, 24, 40),
    (323, 90, 24, 40),
    (358, 86, 24, 40),
    (396, 84, 24, 40),
)
ANALOG_ROIS = (
    (436, 168, 64, 64),  # Recenter the 100-L dial; verified on original camera frames.
    (397, 254, 64, 64),
    (321, 287, 64, 64),
    (217, 254, 64, 64),
)

ANALOG_ERROR = 3
DIGIT_UNCERTAINTY = 0.2
DIGIT_BAND = 3
DIGIT_TRANSITION_AREA_PREDECESSOR = 0.7
DIGIT_TRANSITION_AREA_FORWARD = 9.7
ANALOG_TO_DIGIT_TRANSITION_START = 9.2


@dataclass
class Reading:
    value_m3: float
    raw: str
    confidence: float
    digits: list[float]
    analog: list[float]
    digit_confidences: list[float]


def atomic_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def load_state() -> dict[str, Any]:
    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        state["validated_m3"] = float(state["validated_m3"])
        return state
    except Exception:
        return {
            "validated_m3": round(INITIAL_M3, 4),
            "last_good_epoch": 0.0,
            "last_value_epoch": 0.0,
            "last_candidate_m3": None,
            "last_candidate_epoch": 0.0,
            "recent_candidates": [],
            "resync_candidates": [],
            "flow_l_min": 0.0,
            "accepted_samples": 0,
            "rejected_samples": 0,
        }


def rotate_for_rois(image: np.ndarray) -> np.ndarray:
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), ROTATE_DEGREES, 1.0)
    return cv2.warpAffine(
        image,
        matrix,
        (width, height),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255),
    )


def crop(image: np.ndarray, roi: tuple[int, int, int, int]) -> np.ndarray:
    x, y, width, height = roi
    result = image[y : y + height, x : x + width]
    if result.shape[:2] != (height, width):
        raise ValueError(f"ROI outside image: {roi}, image={image.shape}")
    return result


class MeterRecognizer:
    def __init__(self) -> None:
        self.digit = Interpreter(model_path=str(DIGIT_MODEL), num_threads=2)
        self.digit.allocate_tensors()
        self.digit_input = self.digit.get_input_details()[0]["index"]
        self.digit_output = self.digit.get_output_details()[0]["index"]

        self.analog = Interpreter(model_path=str(ANALOG_MODEL), num_threads=2)
        self.analog.allocate_tensors()
        self.analog_input = self.analog.get_input_details()[0]["index"]
        self.analog_output = self.analog.get_output_details()[0]["index"]

        self.registration_reference = cv2.imread(
            str(REGISTRATION_REFERENCE), cv2.IMREAD_GRAYSCALE
        )
        self.registration_mask: np.ndarray | None = None
        if self.registration_reference is None:
            LOG.warning(
                "registration reference unavailable at %s; using fixed camera coordinates",
                REGISTRATION_REFERENCE,
            )
        elif self.registration_reference.shape != (480, 640):
            LOG.warning(
                "registration reference has unexpected shape %s; using fixed camera coordinates",
                self.registration_reference.shape,
            )
            self.registration_reference = None
        else:
            self.registration_reference = cv2.GaussianBlur(
                self.registration_reference, (5, 5), 0
            )
            self.registration_mask = np.zeros((480, 640), dtype=np.uint8)
            cv2.circle(self.registration_mask, (320, 240), 205, 255, -1)

    def register_camera_image(self, image: np.ndarray) -> np.ndarray:
        """Align small camera shifts to the calibrated reference image.

        The water-meter face contains enough static print and rim detail for a
        constrained Euclidean registration.  Changing rollers, hands and glare
        are deliberately outweighed by the full circular face.  Unsafe or weak
        transformations are rejected before the calibrated ROIs are read.
        """

        if self.registration_reference is None or self.registration_mask is None:
            return image
        current = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        current = cv2.GaussianBlur(current, (5, 5), 0)
        warp = np.eye(2, 3, dtype=np.float32)
        criteria = (
            cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT,
            100,
            1e-6,
        )
        try:
            score, warp = cv2.findTransformECC(
                self.registration_reference,
                current,
                warp,
                cv2.MOTION_EUCLIDEAN,
                criteria,
                self.registration_mask,
                5,
            )
        except cv2.error as exc:
            raise ValueError("camera image could not be aligned to the meter reference") from exc

        angle_degrees = math.degrees(math.atan2(float(warp[1, 0]), float(warp[0, 0])))
        shift_x = float(warp[0, 2])
        shift_y = float(warp[1, 2])
        if (
            not all(math.isfinite(v) for v in (score, angle_degrees, shift_x, shift_y))
            or score < REGISTRATION_MIN_SCORE
            or abs(angle_degrees) > REGISTRATION_MAX_ROTATE_DEGREES
            or abs(shift_x) > REGISTRATION_MAX_SHIFT_PX
            or abs(shift_y) > REGISTRATION_MAX_SHIFT_PX
        ):
            LOG.warning(
                "image registration rejected score=%.3f angle=%.2f shift=(%.1f, %.1f)",
                score,
                angle_degrees,
                shift_x,
                shift_y,
            )
            raise ValueError("camera image alignment is outside the calibrated limits")

        return cv2.warpAffine(
            image,
            warp,
            (640, 480),
            flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(255, 255, 255),
        )

    @staticmethod
    def _rgb_tensor(image: np.ndarray, size: tuple[int, int]) -> np.ndarray:
        resized = cv2.resize(image, size, interpolation=cv2.INTER_LINEAR)
        return resized[:, :, ::-1].astype(np.float32)[None, ...]

    def infer_digit(self, image: np.ndarray) -> tuple[float, float]:
        self.digit.set_tensor(self.digit_input, self._rgb_tensor(image, (20, 32)))
        self.digit.invoke()
        output = self.digit.get_tensor(self.digit_output)[0]
        number = int(np.argmax(output))
        plus = (number + 1) % 10
        minus = (number - 1) % 10
        if output[plus] > output[minus]:
            result = number + output[plus] / max(output[plus] + output[number], 1e-9)
        else:
            result = number - output[minus] / max(output[number] + output[minus], 1e-9)
        return float(result % 10), float(output[number])

    def infer_analog(self, image: np.ndarray) -> tuple[float, float]:
        self.analog.set_tensor(self.analog_input, self._rgb_tensor(image, (32, 32)))
        self.analog.invoke()
        output = self.analog.get_tensor(self.analog_output)[0]
        result = (math.atan2(float(output[0]), float(output[1])) / (math.pi * 2) + 2) % 1
        magnitude = min(float(np.linalg.norm(output)) / 0.45, 1.0)
        return result * 10, magnitude

    def recognize(self, jpeg: bytes) -> tuple[Reading, np.ndarray]:
        image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        if image is None or image.shape[:2] != (480, 640):
            raise ValueError(f"unexpected camera image: {None if image is None else image.shape}")
        image = self.register_camera_image(image)
        aligned = rotate_for_rois(image)

        digit_results = [self.infer_digit(crop(aligned, roi)) for roi in DIGIT_ROIS]
        analog_results = [self.infer_analog(crop(aligned, roi)) for roi in ANALOG_ROIS]
        digits = [result[0] for result in digit_results]
        analog = [result[0] for result in analog_results]
        digit_confidences = [result[1] for result in digit_results]
        analog_confidences = [result[1] for result in analog_results]
        raw = build_raw_reading(digits, analog)
        confidence = min(digit_confidences + analog_confidences)
        return (
            Reading(
                value_m3=float(raw),
                raw=raw,
                confidence=confidence,
                digits=digits,
                analog=analog,
                digit_confidences=digit_confidences,
            ),
            aligned,
        )


def pointer_eval_analog(number: float, predecessor: int) -> int:
    if predecessor == -1:
        return int(math.floor(number))
    number_min = number - ANALOG_ERROR / 10.0
    number_max = number + ANALOG_ERROR / 10.0
    if int(math.floor(number_max)) - int(math.floor(number_min)) != 0:
        if predecessor <= ANALOG_ERROR:
            return int(math.floor(number_max)) % 10
        if predecessor >= 10 - ANALOG_ERROR:
            return int(math.floor(number_min)) % 10
    return int(math.floor(number)) % 10


def pointer_eval_analog_to_digit(
    number: float, numeral_preceder: float, evaluated_predecessor: int
) -> int:
    after = int(math.floor(number * 10)) % 10
    before = int(math.floor(number)) % 10
    rounded_up = False
    if after >= (10 - DIGIT_UNCERTAINTY * 10) or (
        evaluated_predecessor <= 4 and after >= 6
    ):
        result = int(round(number)) % 10
        rounded_up = True
        before = result
    else:
        result = int(math.trunc(number)) % 10
    if (
        evaluated_predecessor >= 6
        and (
            numeral_preceder > ANALOG_TO_DIGIT_TRANSITION_START
            or numeral_preceder <= 0.2
        )
        and rounded_up
    ):
        result = (before - 1) % 10
    return result


def pointer_eval_hybrid(
    number: float,
    numeral_preceder: float,
    evaluated_predecessor: int,
    analog_predecessor: bool = False,
) -> int:
    if evaluated_predecessor < 0:
        return int(math.trunc(round((number % 10) * 100))) // 100
    if analog_predecessor:
        return pointer_eval_analog_to_digit(number, numeral_preceder, evaluated_predecessor)
    after = int(math.floor(number * 10)) % 10
    before = int(math.floor(number)) % 10
    if (
        DIGIT_TRANSITION_AREA_PREDECESSOR
        <= numeral_preceder
        <= 10.0 - DIGIT_TRANSITION_AREA_PREDECESSOR
    ):
        if after <= DIGIT_BAND or after >= 10 - DIGIT_BAND:
            return int(round(number)) % 10
        return int(math.trunc(number)) % 10
    if evaluated_predecessor <= 1:
        return (before + 1) % 10 if after > 5 else before
    if DIGIT_TRANSITION_AREA_FORWARD >= numeral_preceder or after >= 4:
        return before
    return (before - 1) % 10


def build_raw_reading(digits: list[float], analog: list[float]) -> str:
    analog_evaluated: list[int] = []
    predecessor = -1
    for value in reversed(analog):
        predecessor = pointer_eval_analog(value, predecessor)
        analog_evaluated.insert(0, predecessor)

    digit_evaluated: list[int] = [0] * len(digits)
    predecessor = pointer_eval_hybrid(
        digits[-1], analog[0], analog_evaluated[0], analog_predecessor=True
    )
    digit_evaluated[-1] = predecessor
    for index in range(len(digits) - 2, -1, -1):
        predecessor = pointer_eval_hybrid(
            digits[index], digits[index + 1], predecessor
        )
        digit_evaluated[index] = predecessor
    return "".join(map(str, digit_evaluated)) + "." + "".join(
        map(str, analog_evaluated)
    )


def try_stale_resync(
    state: dict[str, Any], reading: Reading, now: float
) -> tuple[bool, str]:
    """Re-establish a baseline after a long stale period using a dense cluster.

    The normal per-image rate guard deliberately cannot accept a large jump.  If
    the service has been stale for a while, however, that would otherwise leave
    it stuck forever.  A re-sync therefore needs many recent, high-confidence
    images agreeing on the same reading.  Large digit-recognition errors and a
    total increase that is implausible for the elapsed outage remain blocked.
    """

    validated = float(state["validated_m3"])
    last_good = float(state.get("last_good_epoch", 0.0))
    if last_good <= 0 or now - last_good < RESYNC_AFTER_S:
        return False, "re-sync waiting for stale interval"

    delta_m3 = reading.value_m3 - validated
    if delta_m3 <= 0 or delta_m3 > RESYNC_MAX_DELTA_M3:
        return False, f"re-sync delta {delta_m3:.4f} m3 outside safe range"

    stale_hours = max((now - last_good) / 3600.0, RESYNC_AFTER_S / 3600.0)
    allowed_l = RESYNC_BASE_ALLOWANCE_L + RESYNC_AVG_ALLOWANCE_L_H * stale_hours
    if delta_m3 * 1000.0 > allowed_l:
        return False, (
            f"re-sync total {delta_m3 * 1000.0:.1f} L "
            f"> elapsed allowance {allowed_l:.1f} L"
        )

    samples = []
    for sample in state.get("resync_candidates", []):
        try:
            epoch = float(sample["epoch"])
            value = float(sample["value"])
        except (KeyError, TypeError, ValueError):
            continue
        if now - epoch <= RESYNC_WINDOW_S:
            samples.append({"epoch": epoch, "value": value})
    samples = samples[-60:]
    state["resync_candidates"] = samples

    values = np.asarray([sample["value"] for sample in samples], dtype=np.float64)
    best = np.asarray([], dtype=np.float64)
    for center in values:
        inliers = values[np.abs(values - center) <= RESYNC_TOLERANCE_M3]
        if len(inliers) > len(best):
            best = inliers

    required = max(RESYNC_MIN_SAMPLES, math.ceil(len(values) * 0.6))
    if len(best) < required:
        return False, f"re-sync cluster {len(best)}/{required} samples"

    cluster_median = float(np.median(best))
    if abs(reading.value_m3 - cluster_median) > RESYNC_TOLERANCE_M3:
        return False, "re-sync current sample is outside dominant cluster"
    # Water can legitimately be running while the cluster is collected.  Use
    # the current in-cluster sample when it is newer/higher so the recovered
    # baseline does not immediately lag behind a monotonic meter.
    candidate = round(max(cluster_median, reading.value_m3), 4)
    if candidate <= validated:
        return False, "re-sync median did not advance"

    state["validated_m3"] = candidate
    state["last_candidate_m3"] = candidate
    state["last_candidate_epoch"] = now
    state["recent_candidates"] = [candidate, candidate, candidate]
    state["resync_candidates"] = []
    state["last_good_epoch"] = now
    state["last_value_epoch"] = now
    state["flow_l_min"] = 0.0
    state["accepted_samples"] = int(state.get("accepted_samples", 0)) + 1
    state["consecutive_rejections"] = 0
    state["resync_count"] = int(state.get("resync_count", 0)) + 1
    state["last_resync_epoch"] = now
    return True, f"stale re-sync from {validated:.4f} to {candidate:.4f} m3"


def validate_reading(state: dict[str, Any], reading: Reading, now: float) -> tuple[bool, str]:
    """Confirm only consecutive fresh images, not scattered positive outliers."""
    last_observation = float(state.get("last_observation_epoch", 0.0))
    if last_observation <= 0 or now - last_observation > CONFIRM_MAX_GAP_S:
        state["recent_candidates"] = []
        state["last_candidate_m3"] = None
    state["last_observation_epoch"] = now
    # Include contrary high-confidence images in the re-sync denominator too.
    # Counting only positive jumps could promote a minority of wrong images.
    if math.isfinite(reading.value_m3) and math.isfinite(reading.confidence) and reading.confidence >= MIN_CONFIDENCE:
        samples = [s for s in state.get("resync_candidates", [])
                   if 0 <= now - float(s["epoch"]) <= RESYNC_WINDOW_S]
        samples.append({"epoch": now, "value": reading.value_m3})
        state["resync_candidates"] = samples[-60:]
    accepted, reason = _validate_reading(state, reading, now)
    if not accepted and reason != "warming up temporal median":
        state["recent_candidates"] = []
        state["last_candidate_m3"] = None
    return accepted, reason


def _validate_reading(state: dict[str, Any], reading: Reading, now: float) -> tuple[bool, str]:
    validated = float(state["validated_m3"])
    if not math.isfinite(reading.value_m3) or not math.isfinite(reading.confidence):
        state["rejected_samples"] = int(state.get("rejected_samples", 0)) + 1
        state["consecutive_rejections"] = int(state.get("consecutive_rejections", 0)) + 1
        return False, "non-finite recognition"
    if reading.confidence < MIN_CONFIDENCE:
        state["rejected_samples"] = int(state.get("rejected_samples", 0)) + 1
        state["consecutive_rejections"] = int(state.get("consecutive_rejections", 0)) + 1
        return False, f"confidence {reading.confidence:.3f} below {MIN_CONFIDENCE:.3f}"

    previous = state.get("last_candidate_m3")
    previous_epoch = float(state.get("last_candidate_epoch", 0.0))
    if previous is None:
        previous = validated
        previous_epoch = now - CAPTURE_INTERVAL_S
    elapsed_s = max(now - previous_epoch, CAPTURE_INTERVAL_S)
    # A single image must never establish a large new baseline.  Even after a
    # camera outage, require a fresh, smooth three-image ramp before advancing.
    per_image_elapsed_s = min(elapsed_s, CAPTURE_INTERVAL_S * 2)
    allowed_delta = MAX_RATE_M3_MIN * per_image_elapsed_s / 60.0 + 0.001

    if reading.value_m3 < validated - NEGATIVE_TOLERANCE_M3:
        state["rejected_samples"] = int(state.get("rejected_samples", 0)) + 1
        state["consecutive_rejections"] = int(state.get("consecutive_rejections", 0)) + 1
        return False, f"negative jump {reading.value_m3:.4f} < {validated:.4f}"
    if reading.value_m3 < float(previous) - NEGATIVE_TOLERANCE_M3:
        # Recover immediately when one accepted-looking high image poisoned the
        # pending sequence but the camera has returned to the validated value.
        if abs(reading.value_m3 - validated) <= 0.002:
            previous = reading.value_m3
            state["last_candidate_m3"] = reading.value_m3
            state["last_candidate_epoch"] = now
            state["recent_candidates"] = [reading.value_m3]
        else:
            state["rejected_samples"] = int(state.get("rejected_samples", 0)) + 1
            state["consecutive_rejections"] = int(state.get("consecutive_rejections", 0)) + 1
            return False, f"sequence went backwards {reading.value_m3:.4f} < {float(previous):.4f}"
    if reading.value_m3 - float(previous) > allowed_delta:
        resynced, resync_reason = try_stale_resync(state, reading, now)
        if resynced:
            return True, resync_reason
        state["rejected_samples"] = int(state.get("rejected_samples", 0)) + 1
        state["consecutive_rejections"] = int(state.get("consecutive_rejections", 0)) + 1
        return False, (
            f"instantaneous jump {(reading.value_m3 - float(previous)) * 1000:.1f} L "
            f"> {allowed_delta * 1000:.1f} L; {resync_reason}"
        )

    state["last_candidate_m3"] = reading.value_m3
    state["last_candidate_epoch"] = now
    recent = deque((float(v) for v in state.get("recent_candidates", [])), maxlen=3)
    recent.append(reading.value_m3)
    state["recent_candidates"] = list(recent)

    if len(recent) < 3:
        return False, "warming up temporal median"

    state["accepted_samples"] = int(state.get("accepted_samples", 0)) + 1
    state["consecutive_rejections"] = 0
    state["last_good_epoch"] = now

    candidate = float(np.median(np.asarray(recent, dtype=np.float64)))
    candidate = max(candidate, validated)
    previous_value_epoch = float(state.get("last_value_epoch", 0.0))
    if candidate > validated:
        flow_elapsed_s = max(now - previous_value_epoch, CAPTURE_INTERVAL_S)
        flow_l_min = (candidate - validated) * 1000 * 60 / flow_elapsed_s
        state["flow_l_min"] = round(max(0.0, min(flow_l_min, 50.0)), 3)
        state["validated_m3"] = round(candidate, 4)
        state["last_value_epoch"] = now
    else:
        state["flow_l_min"] = 0.0
        if previous_value_epoch == 0:
            state["last_value_epoch"] = now
    return True, "confirmed"


def annotate(image: np.ndarray, reading: Reading, accepted: bool, reason: str) -> np.ndarray:
    result = image.copy()
    color = (30, 190, 30) if accepted else (20, 20, 220)
    for roi in DIGIT_ROIS + ANALOG_ROIS:
        x, y, width, height = roi
        cv2.rectangle(result, (x, y), (x + width, y + height), color, 1)
    cv2.putText(
        result,
        f"{reading.raw} conf={reading.confidence:.2f} {reason[:70]}",
        (15, 25),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        color,
        2,
        cv2.LINE_AA,
    )
    return result


def preserve_evidence(jpeg: bytes, reading: Reading, state: dict[str, Any],
                      accepted: bool, reason: str, now: float) -> None:
    """Keep bounded original frames for replay; never change the meter baseline."""
    archive = DEBUG_DIR / "archive"
    archive.mkdir(parents=True, exist_ok=True)
    key = f"{int(now * 1000):013d}"
    (archive / (key + ".jpg")).write_bytes(jpeg)
    atomic_json(archive / (key + ".json"), {
        "epoch": now, "raw": reading.raw, "confidence": reading.confidence,
        "digits": reading.digits, "analog": reading.analog,
        "digit_confidences": reading.digit_confidences,
        "accepted": accepted, "reason": reason,
        "validated_m3": state["validated_m3"],
        "last_good_epoch": state.get("last_good_epoch", 0),
    })
    for old in sorted(archive.glob("*.jpg"))[:-EVIDENCE_MAX_RECORDS]:
        old.unlink()
        old.with_suffix(".json").unlink(missing_ok=True)


def discovery_payloads() -> dict[str, dict[str, Any]]:
    device = {
        "identifiers": ["stadtwasser_vm_vision"],
        "name": "Stadtwasser VM Erkennung",
        "manufacturer": "Lanz",
        "model": "ESP camera plus Debian TFLite validator",
    }
    availability = [{"topic": f"{MQTT_BASE}/availability"}]
    common = {"device": device, "availability": availability, "origin": {"name": "stadtwasser-vision"}}
    return {
        "homeassistant/sensor/stadtwasser_vm_zaehlerstand/config": {
            **common,
            "name": "Stadtwasser VM Zählerstand",
            "object_id": "stadtwasser_vm_zaehlerstand",
            "unique_id": "stadtwasser_vm_zaehlerstand",
            "state_topic": f"{MQTT_BASE}/state",
            "value_template": "{{ value_json.value_m3 }}",
            "unit_of_measurement": "m³",
            "device_class": "water",
            "state_class": "total_increasing",
            "json_attributes_topic": f"{MQTT_BASE}/state",
            "json_attributes_template": "{{ {'last_valid_measurement': value_json.get('last_good_timestamp'), 'measurement_stale': value_json.get('stale', true)} | to_json }}",
        },
        "homeassistant/sensor/stadtwasser_vm_rohwert/config": {
            **common,
            "name": "Stadtwasser VM Rohwert",
            "object_id": "stadtwasser_vm_rohwert",
            "unique_id": "stadtwasser_vm_rohwert",
            "state_topic": f"{MQTT_BASE}/state",
            "value_template": "{{ value_json.raw_m3 }}",
            "unit_of_measurement": "m³",
        },
        "homeassistant/sensor/stadtwasser_vm_durchfluss/config": {
            **common,
            "name": "Stadtwasser VM Durchfluss",
            "object_id": "stadtwasser_vm_durchfluss",
            "unique_id": "stadtwasser_vm_durchfluss",
            "state_topic": f"{MQTT_BASE}/state",
            "value_template": "{{ value_json.flow_l_min }}",
            "unit_of_measurement": "L/min",
            "state_class": "measurement",
            "device_class": "volume_flow_rate",
            "availability_mode": "all",
            "availability": availability + [{
                "topic": f"{MQTT_BASE}/state",
                "value_template": "{{ 'offline' if value_json.get('stale', true) else 'online' }}",
            }],
        },
        "homeassistant/sensor/stadtwasser_vm_confidence/config": {
            **common,
            "name": "Stadtwasser VM Konfidenz",
            "object_id": "stadtwasser_vm_confidence",
            "unique_id": "stadtwasser_vm_confidence",
            "state_topic": f"{MQTT_BASE}/state",
            "value_template": "{{ value_json.confidence }}",
            "unit_of_measurement": "%",
            "state_class": "measurement",
        },
        "homeassistant/binary_sensor/stadtwasser_vm_problem/config": {
            **common,
            "name": "Stadtwasser VM Problem",
            "object_id": "stadtwasser_vm_problem",
            "unique_id": "stadtwasser_vm_problem",
            "state_topic": f"{MQTT_BASE}/state",
            "value_template": "{{ value_json.problem }}",
            "payload_on": True,
            "payload_off": False,
            "device_class": "problem",
        },
        "homeassistant/binary_sensor/stadtwasser_vm_stale/config": {
            **common,
            "name": "Stadtwasser VM Veraltet",
            "object_id": "stadtwasser_vm_stale",
            "unique_id": "stadtwasser_vm_stale",
            "state_topic": f"{MQTT_BASE}/state",
            "value_template": "{{ value_json.stale }}",
            "payload_on": True,
            "payload_off": False,
            "device_class": "problem",
        },
    }


class Publisher:
    def __init__(self) -> None:
        self.client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id="stadtwasser-vision-ct102",
        )
        self.client.on_connect = self._on_connect
        if MQTT_USER:
            self.client.username_pw_set(MQTT_USER, MQTT_PASSWORD)
        self.client.will_set(f"{MQTT_BASE}/availability", "offline", qos=1, retain=True)
        self.client.connect(MQTT_HOST, MQTT_PORT, 30)
        self.client.loop_start()

    def _on_connect(
        self,
        client: mqtt.Client,
        _userdata: Any,
        _flags: mqtt.ConnectFlags,
        reason_code: mqtt.ReasonCode,
        _properties: mqtt.Properties | None,
    ) -> None:
        if reason_code != 0:
            LOG.error("MQTT connection failed: %s", reason_code)
            return
        client.publish(f"{MQTT_BASE}/availability", "online", qos=1, retain=True)
        for topic, payload in discovery_payloads().items():
            client.publish(topic, json.dumps(payload), qos=1, retain=True)

    def publish(self, payload: dict[str, Any]) -> None:
        self.client.publish(f"{MQTT_BASE}/state", json.dumps(payload), qos=1, retain=True)

    def close(self) -> None:
        self.client.publish(f"{MQTT_BASE}/availability", "offline", qos=1, retain=True).wait_for_publish()
        self.client.disconnect()
        self.client.loop_stop()


def fetch_jpeg() -> bytes:
    request = urllib.request.Request(ESP_CAPTURE_URL, headers={"User-Agent": "stadtwasser-vision/1"})
    with urllib.request.urlopen(request, timeout=CAPTURE_TIMEOUT_S) as response:
        content = response.read()
        if response.status != 200 or not content.startswith(b"\xff\xd8"):
            raise RuntimeError(f"camera returned status={response.status}, bytes={len(content)}")
        return content


def main() -> int:
    logging.basicConfig(
        level=os.environ.get("STADTWASSER_LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    DEBUG_DIR.mkdir(parents=True, exist_ok=True)
    recognizer = MeterRecognizer()
    state = load_state()
    publisher = Publisher()
    running = True
    capture_failure_streak = 0
    last_evidence_epoch = 0.0

    def stop(_signum: int, _frame: Any) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    try:
        while running:
            started = time.monotonic()
            now = time.time()
            accepted = False
            reason = "capture failed"
            reading: Reading | None = None
            try:
                jpeg = fetch_jpeg()
                reading, aligned = recognizer.recognize(jpeg)
                capture_failure_streak = 0
                accepted, reason = validate_reading(state, reading, now)
                annotated = annotate(aligned, reading, accepted, reason)
                cv2.imwrite(str(DEBUG_DIR / "latest.jpg"), annotated)
                if not accepted:
                    cv2.imwrite(str(DEBUG_DIR / "last_rejected.jpg"), annotated)
                if now - last_evidence_epoch >= EVIDENCE_INTERVAL_S:
                    try:
                        preserve_evidence(jpeg, reading, state, accepted, reason, now)
                        last_evidence_epoch = now
                    except OSError:
                        LOG.exception("could not preserve recognition evidence")
                LOG.info(
                    "raw=%s validated=%.4f confidence=%.3f accepted=%s reason=%s",
                    reading.raw,
                    float(state["validated_m3"]),
                    reading.confidence,
                    accepted,
                    reason,
                )
            except Exception as exc:
                capture_failure_streak += 1
                state["recent_candidates"] = []
                state["last_candidate_m3"] = None
                state["rejected_samples"] = int(state.get("rejected_samples", 0)) + 1
                state["consecutive_rejections"] = int(state.get("consecutive_rejections", 0)) + 1
                reason = f"{type(exc).__name__}: {exc}"
                LOG.exception("recognition failed")

            last_good = float(state.get("last_good_epoch", 0.0))
            stale = last_good == 0 or now - last_good > STALE_AFTER_S
            consecutive_rejections = int(state.get("consecutive_rejections", 0))
            payload = {
                "value_m3": round(float(state["validated_m3"]), 4),
                "raw_m3": None if reading is None else reading.value_m3,
                "raw_text": None if reading is None else reading.raw,
                "flow_l_min": round(float(state.get("flow_l_min", 0.0)), 3),
                "confidence": 0 if reading is None else round(reading.confidence * 100, 1),
                "valid": accepted,
                "problem": stale or consecutive_rejections >= PROBLEM_AFTER_REJECTIONS,
                "stale": stale,
                "reason": reason,
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "last_good_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(last_good)) if last_good > 0 else None,
                "accepted_samples": int(state.get("accepted_samples", 0)),
                "rejected_samples": int(state.get("rejected_samples", 0)),
                "consecutive_rejections": consecutive_rejections,
                "resync_count": int(state.get("resync_count", 0)),
                "last_resync_epoch": float(state.get("last_resync_epoch", 0.0)),
                "capture_failure_streak": capture_failure_streak,
            }
            state["last_payload"] = payload
            atomic_json(STATE_PATH, state)
            publisher.publish(payload)

            loop_interval_s = CAPTURE_INTERVAL_S
            if capture_failure_streak:
                loop_interval_s = min(
                    CAPTURE_FAILURE_MAX_BACKOFF_S,
                    CAPTURE_INTERVAL_S * (2 ** min(capture_failure_streak, 5)),
                )
                LOG.warning(
                    "camera unavailable for %d consecutive attempts; retrying in %.0f seconds",
                    capture_failure_streak,
                    loop_interval_s,
                )
            remaining = loop_interval_s - (time.monotonic() - started)
            if remaining > 0:
                time.sleep(remaining)
    finally:
        publisher.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
