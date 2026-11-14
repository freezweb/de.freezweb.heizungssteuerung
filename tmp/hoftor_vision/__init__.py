"""Lokale, fehlersichere Hoftor-Endlagenerkennung fuer Home Assistant."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
from pathlib import Path
from statistics import fmean
import re

from aiohttp import ClientError
import voluptuous as vol
from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat

from homeassistant.components.camera import async_get_image
from homeassistant.const import CONF_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import homeassistant.helpers.config_validation as cv

DOMAIN = "hoftor_vision"
SERVICE_CLASSIFY = "classify"
SERVICE_CLASSIFY_AI = "classify_ai"
SERVICE_CAPTURE = "capture_reference"
CONF_POSITION = "position"
CONF_LABEL = "label"
CONF_SECRET_NAME = "secret_name"
CONF_MODEL = "model"
VALID_POSITIONS = {"offen", "geschlossen"}
REFERENCE_DIR = "hoftor_vision"
DEFAULT_GROQ_SECRET = "groq_api_key"
DEFAULT_GROQ_MODEL = "qwen/qwen3.8-27b"
GROQ_CHAT_COMPLETIONS_URL = "https://api.groq.com/openai/v1/chat/completions"
MAX_AI_REFERENCES_PER_POSITION = 1
FEATURE_WEIGHTS = {
    "gate_edges": 0.48,
    "gate_tone": 0.22,
    "context_edges": 0.20,
    "context_tone": 0.10,
}

_LOGGER = logging.getLogger(__name__)

CAMERA_SCHEMA = vol.Schema({vol.Required(CONF_ENTITY_ID): cv.entity_id})
CLASSIFY_AI_SCHEMA = CAMERA_SCHEMA.extend(
    {
        vol.Optional(CONF_SECRET_NAME, default=DEFAULT_GROQ_SECRET): cv.string,
        vol.Optional(CONF_MODEL, default=DEFAULT_GROQ_MODEL): cv.string,
    }
)
CAPTURE_SCHEMA = CAMERA_SCHEMA.extend(
    {
        vol.Required(CONF_POSITION): vol.In(sorted(VALID_POSITIONS)),
        vol.Optional(CONF_LABEL): cv.string,
    }
)


async def async_setup(hass: HomeAssistant, _config: dict) -> bool:
    async def classify(call: ServiceCall) -> dict:
        entity_id = call.data[CONF_ENTITY_ID]
        try:
            last_result = {"position": "unklar", "reason": "keine_auswertung"}
            votes = {"offen": 0, "geschlossen": 0}
            last_recognized = {}
            # Manche Kameras liefern beim Abruf zunächst ein älteres I-Frame.
            # Einzelne alte oder verrauschte Bilder werden verworfen. Eine
            # Endlage gilt erst nach einer stabilen Serie oder einer sehr
            # deutlichen Mehrheit als bestätigt. Nur wenn über rund 20 Sekunden
            # nichts Belastbares entsteht, meldet der Dienst wirklich unklar.
            max_attempts = 30
            for attempt in range(1, max_attempts + 1):
                image = await async_get_image(hass, entity_id, timeout=15)
                last_result = await hass.async_add_executor_job(
                    _classify_bytes,
                    image.content,
                    _reference_path(hass, "offen"),
                    _reference_path(hass, "geschlossen"),
                )
                position = last_result["position"]
                if position in VALID_POSITIONS:
                    votes[position] += 1
                    last_recognized[position] = last_result
                    other = "geschlossen" if position == "offen" else "offen"
                    stable = votes[position] >= 4 and votes[other] == 0
                    robust_majority = votes[position] >= 6 and votes[other] <= 1
                    if stable or robust_majority:
                        result = dict(last_recognized[position])
                        result["samples"] = attempt
                        result["discarded_samples"] = attempt - votes[position]
                        return result
                if attempt < max_attempts:
                    await asyncio.sleep(0.7)
            last_result["position"] = "unklar"
            last_result["reason"] = (
                "widerspruechliche_endlage"
                if votes["offen"] and votes["geschlossen"]
                else "keine_stabile_endlage"
            )
            last_result["samples"] = max_attempts
            last_result["discarded_samples"] = (
                max_attempts - max(votes["offen"], votes["geschlossen"])
            )
            result = last_result
        except Exception as exc:  # Ein Fehler darf nie als Endlage gelten.
            _LOGGER.exception("Hoftor-Bildklassifizierung fehlgeschlagen")
            return {"position": "unklar", "reason": str(exc)}
        return result

    async def capture_reference(call: ServiceCall) -> None:
        entity_id = call.data[CONF_ENTITY_ID]
        position = call.data[CONF_POSITION]
        label = call.data.get(CONF_LABEL)
        image = await async_get_image(hass, entity_id, timeout=15)
        await hass.async_add_executor_job(
            _write_reference, image.content, _reference_path(hass, position, label)
        )

    async def classify_ai(call: ServiceCall) -> dict:
        entity_id = call.data[CONF_ENTITY_ID]
        secret_name = call.data[CONF_SECRET_NAME]
        model = call.data[CONF_MODEL]
        try:
            api_key = await hass.async_add_executor_job(
                _read_secret, hass.config.path("secrets.yaml"), secret_name
            )
            if not api_key:
                return {
                    "position": "unklar",
                    "confidence": 0,
                    "reason": f"secret_{secret_name}_fehlt",
                    "model": model,
                }
            image = await async_get_image(hass, entity_id, timeout=15)
            session = async_get_clientsession(hass)
            open_references = await hass.async_add_executor_job(
                _ai_reference_images, _reference_path(hass, "offen")
            )
            closed_references = await hass.async_add_executor_job(
                _ai_reference_images, _reference_path(hass, "geschlossen")
            )
            return await _classify_ai_bytes(
                session,
                image.content,
                api_key,
                model,
                open_references,
                closed_references,
            )
        except Exception as exc:  # Externe KI darf nie als Wahrheit geraten werden.
            _LOGGER.exception("Hoftor-KI-Klassifizierung fehlgeschlagen")
            return {
                "position": "unklar",
                "confidence": 0,
                "reason": str(exc),
                "model": model,
            }

    hass.services.async_register(
        DOMAIN,
        SERVICE_CLASSIFY,
        classify,
        schema=CAMERA_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_CLASSIFY_AI,
        classify_ai,
        schema=CLASSIFY_AI_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_CAPTURE, capture_reference, schema=CAPTURE_SCHEMA
    )
    return True


def _reference_path(hass: HomeAssistant, position: str, label: str | None = None) -> Path:
    suffix = ""
    if label:
        safe_label = re.sub(r"[^a-z0-9_-]+", "_", label.strip().lower())
        if safe_label:
            suffix = f"_{safe_label}"
    return Path(hass.config.path(REFERENCE_DIR, f"{position}{suffix}.jpg"))


def _reference_candidates(path: Path) -> list[Path]:
    candidates = [path]
    candidates.extend(sorted(path.parent.glob(f"{path.stem}_*.jpg")))
    seen: set[Path] = set()
    existing: list[Path] = []
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved in seen or not candidate.exists():
            continue
        seen.add(resolved)
        existing.append(candidate)
    return existing


def _write_reference(content: bytes, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _read_secret(secrets_path: str, secret_name: str) -> str | None:
    path = Path(secrets_path)
    if not path.exists():
        return None
    pattern = re.compile(rf"^\s*{re.escape(secret_name)}\s*:\s*(.+?)\s*$")
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("#"):
            continue
        match = pattern.match(line)
        if not match:
            continue
        value = match.group(1).strip()
        if "#" in value and not value.startswith(("'", '"')):
            value = value.split("#", 1)[0].strip()
        return value.strip("'\"")
    return None


def _ai_reference_sort_key(path: Path) -> tuple[int, str]:
    name = path.stem.lower()
    if "tag" in name:
        priority = 0
    elif "_" not in name:
        priority = 1
    elif "nacht" in name:
        priority = 2
    else:
        priority = 3
    return (priority, path.name)


def _ai_reference_images(path: Path) -> list[tuple[str, bytes]]:
    candidates = sorted(_reference_candidates(path), key=_ai_reference_sort_key)
    images: list[tuple[str, bytes]] = []
    for candidate in candidates[:MAX_AI_REFERENCES_PER_POSITION]:
        images.append((candidate.name, candidate.read_bytes()))
    return images


async def _classify_ai_bytes(
    session,
    content: bytes,
    api_key: str,
    model: str,
    open_references: list[tuple[str, bytes]] | None = None,
    closed_references: list[tuple[str, bytes]] | None = None,
) -> dict:
    image_b64 = base64.b64encode(_ai_gate_crop(content)).decode("ascii")
    prompt = (
        "/nothink /no_think\n"
        "Compare fixed-camera gate images: OFFEN reference, GESCHLOSSEN reference, then CURRENT. "
        "Classify CURRENT by gate geometry, posts, leaves and passage; daylight refs also apply to night/IR. "
        "Return only minified JSON: {\"position\":\"offen|geschlossen|unklar\",\"confidence\":0..1,\"reason\":\"short\"}. "
        "offen = leaves aside and passage open. geschlossen = continuous barrier blocks passage. "
        "unklar if moving, blocked, too dark or confidence below 0.85."
    )
    content_items = [{"type": "text", "text": prompt}]
    for name, reference in open_references or []:
        content_items.append({"type": "text", "text": f"OFFEN reference {name}"})
        content_items.append(
            {
                "type": "image_url",
                "image_url": {
                    "url": "data:image/jpeg;base64,"
                    + base64.b64encode(_ai_gate_crop(reference)).decode("ascii"),
                },
            }
        )
    for name, reference in closed_references or []:
        content_items.append({"type": "text", "text": f"GESCHLOSSEN reference {name}"})
        content_items.append(
            {
                "type": "image_url",
                "image_url": {
                    "url": "data:image/jpeg;base64,"
                    + base64.b64encode(_ai_gate_crop(reference)).decode("ascii"),
                },
            }
        )
    content_items.append({"type": "text", "text": "CURRENT image to classify"})
    content_items.append(
        {
            "type": "image_url",
            "image_url": {
                "url": f"data:image/jpeg;base64,{image_b64}",
            },
        }
    )
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": content_items,
            }
        ],
        "temperature": 0,
        "max_completion_tokens": 128,
        "reasoning_effort": "none",
        "reasoning_format": "hidden",
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    try:
        async with session.post(
            GROQ_CHAT_COMPLETIONS_URL,
            headers=headers,
            json=payload,
            timeout=40,
        ) as response:
            body = await response.text()
            if response.status >= 400:
                _LOGGER.warning(
                    "Groq Hoftor-KI meldet HTTP %s: %s",
                    response.status,
                    body[:300],
                )
                return {
                    "position": "unklar",
                    "confidence": 0,
                    "reason": f"groq_http_{response.status}",
                    "model": model,
                }
    except (TimeoutError, ClientError) as exc:
        return {
            "position": "unklar",
            "confidence": 0,
            "reason": f"groq_request_fehler: {exc}",
            "model": model,
        }

    try:
        data = json.loads(body)
        content_text = data["choices"][0]["message"]["content"]
        answer = _parse_ai_json(content_text)
    except (KeyError, IndexError, json.JSONDecodeError, TypeError) as exc:
        _LOGGER.warning("Groq Hoftor-KI Antwort nicht lesbar: %s", body[:500])
        return {
            "position": "unklar",
            "confidence": 0,
            "reason": f"groq_antwort_unlesbar: {exc}",
            "model": model,
        }

    position = str(answer.get("position", "unklar")).strip().lower()
    if position not in VALID_POSITIONS:
        position = "unklar"
    try:
        confidence = float(answer.get("confidence", 0))
    except (TypeError, ValueError):
        confidence = 0
    confidence = max(0.0, min(1.0, confidence))
    reason = str(answer.get("reason", "keine_begruendung")).strip()
    if confidence < 0.85:
        position = "unklar"
    return {
        "position": position,
        "confidence": round(confidence, 3),
        "reason": reason[:300],
        "model": model,
        "open_references": len(open_references or []),
        "closed_references": len(closed_references or []),
    }


def _parse_ai_json(content_text: str) -> dict:
    try:
        return json.loads(content_text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content_text, re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


def _ai_gate_crop(content: bytes) -> bytes:
    with Image.open(io.BytesIO(content)) as image:
        width, height = image.size
        crop = image.crop(
            (
                int(width * 0.36),
                int(height * 0.10),
                int(width * 0.78),
                int(height * 0.55),
            )
        )
        crop = crop.resize((512, int(512 * crop.height / crop.width)), Image.Resampling.LANCZOS)
        output = io.BytesIO()
        crop.convert("RGB").save(output, format="JPEG", quality=72, optimize=True)
        return output.getvalue()


def _crop(gray: Image.Image, box: tuple[float, float, float, float], size: tuple[int, int]) -> Image.Image:
    width, height = gray.size
    crop = gray.crop(
        (
            int(width * box[0]),
            int(height * box[1]),
            int(width * box[2]),
            int(height * box[3]),
        )
    )
    crop = crop.resize(size, Image.Resampling.LANCZOS)
    crop = crop.filter(ImageFilter.MedianFilter(3))
    return ImageOps.autocontrast(crop, cutoff=0.5)


def _features(content: bytes) -> dict[str, Image.Image | float]:
    with Image.open(io.BytesIO(content)) as image:
        gray = ImageOps.grayscale(image)
        # Der enge Torbereich traegt die Entscheidung. Der groessere Kontext
        # bleibt als Zusatzsignal drin, falls der Torfluegel teilweise verdeckt ist.
        gate = _crop(gray, (0.45, 0.16, 0.74, 0.43), (300, 150))
        context = _crop(gray, (0.39, 0.16, 0.76, 0.49), (296, 148))
        gate_norm = ImageOps.equalize(gate)
        context_norm = ImageOps.equalize(context)
        gate_edges = ImageOps.autocontrast(
            gate_norm.filter(ImageFilter.FIND_EDGES), cutoff=2
        )
        context_edges = ImageOps.autocontrast(
            context_norm.filter(ImageFilter.FIND_EDGES), cutoff=2
        )
        return {
            "gate_edges": gate_edges,
            "gate_tone": gate_norm.filter(ImageFilter.GaussianBlur(1)),
            "context_edges": context_edges,
            "context_tone": context_norm.filter(ImageFilter.GaussianBlur(1)),
            "brightness": ImageStat.Stat(gate).mean[0],
            "contrast": ImageStat.Stat(gate).stddev[0],
        }


def _distance(left: Image.Image, right: Image.Image) -> float:
    diff = ImageChops.difference(left, right)
    return fmean(diff.getdata())


def _feature_distance(left: dict[str, Image.Image | float], right: dict[str, Image.Image | float]) -> float:
    return sum(
        _distance(left[name], right[name]) * weight
        for name, weight in FEATURE_WEIGHTS.items()
    )


def _best_distance(
    current: dict[str, Image.Image | float],
    references: list[tuple[Path, dict[str, Image.Image | float]]],
) -> tuple[float, Path]:
    return min(
        ((_feature_distance(current, feature), path) for path, feature in references),
        key=lambda item: item[0],
    )


def _classify_bytes(content: bytes, open_path: Path, closed_path: Path) -> dict:
    open_paths = _reference_candidates(open_path)
    closed_paths = _reference_candidates(closed_path)
    if not open_paths or not closed_paths:
        return {"position": "unklar", "reason": "referenz_fehlt"}
    current = _features(content)
    open_references = [(path, _features(path.read_bytes())) for path in open_paths]
    closed_references = [(path, _features(path.read_bytes())) for path in closed_paths]
    separations = [
        _feature_distance(open_feature, closed_feature)
        for _, open_feature in open_references
        for _, closed_feature in closed_references
    ]
    separation = fmean(separations)
    open_score, open_reference = _best_distance(current, open_references)
    closed_score, closed_reference = _best_distance(current, closed_references)
    best = min(open_score, closed_score)
    worst = max(open_score, closed_score)
    margin = abs(open_score - closed_score)
    score_ratio = best / worst if worst else 1.0
    margin_ratio = margin / separation if separation else 0.0

    # Fail closed: Teilfahrt, starke Beleuchtungsabweichung oder Verdeckung wird
    # niemals auf eine Endlage geraten.
    # Sonnenstand, Regen und IR-Nachtbild veraendern die Kantenstaerke stark.
    # Die Entscheidung nutzt deshalb mehrere normalisierte Merkmale und bleibt
    # nur unklar, wenn weder Abstand noch Score-Verhaeltnis klar trennen.
    if (
        separation < 4
        or (margin < max(separation * 0.10, 1.2) and score_ratio > 0.94)
        or (best > separation * 2.20 and score_ratio > 0.78)
    ):
        position = "unklar"
        reason = "keine_eindeutige_endlage"
    elif open_score < closed_score:
        position = "offen"
        reason = "offen_referenz"
    else:
        position = "geschlossen"
        reason = "geschlossen_referenz"
    return {
        "position": position,
        "reason": reason,
        "open_score": round(open_score, 3),
        "closed_score": round(closed_score, 3),
        "reference_separation": round(separation, 3),
        "score_ratio": round(score_ratio, 3),
        "margin_ratio": round(margin_ratio, 3),
        "brightness": round(current["brightness"], 1),
        "contrast": round(current["contrast"], 1),
        "open_reference": open_reference.name,
        "closed_reference": closed_reference.name,
        "open_references": len(open_references),
        "closed_references": len(closed_references),
    }
