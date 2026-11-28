"""Menu / price-list extraction for merchant bulk catalog import.

Supports:
1. Menu photo scanning (JPG/PNG/WebP):
   - Uses Gemini Vision when `AI_API_KEY` is configured (server-side only).
   - Falls back to local `tesseract` OCR (multi-PSM: 6, 4, 3, 11) with
     forgiving Indian-menu price parsing when no AI key is configured.
2. CSV file upload (`name,price,description` with or without headers).
3. Plain text / pasted menu lines (`Chicken Biryani - ₹220`, `Masala Dosa 70`, etc.).
"""

from __future__ import annotations

import asyncio
import base64
import csv
import io
import json
import re
from dataclasses import dataclass

import httpx
import structlog
from fastapi import status

from app.core.config import Settings
from app.core.exceptions import AppError

logger = structlog.get_logger(__name__)

_VISION_MENU_PROMPT = (
    "You are an expert OCR and menu-extraction assistant for Indian local businesses "
    "(restaurants, cafes, bakeries, salons, clinics, repair shops). "
    "Carefully read EVERY menu item / product / service and its exact price in INR.\n"
    "Rules:\n"
    "1. Return ONLY a valid JSON array of objects with keys:\n"
    '   - "name_en": string (clean item name in English)\n'
    '   - "name_te": string or null (Telugu name if printed on the menu, otherwise null)\n'
    '   - "price_inr": number or null (numeric price in INR, e.g. 220)\n'
    '   - "description_en": string or null (short note or category/portion if helpful)\n'
    "2. If an item has multiple portion prices (like Half / Full, e.g. 160 / 260), "
    "create separate entries like 'Chicken Biryani (Half)' (160) and "
    "'Chicken Biryani (Full)' (260).\n"
    "3. Read all columns (left, middle, right) accurately — do not mix up prices between rows.\n"
    "4. Skip section headings (e.g. 'Starters', 'Biryanis'), phone numbers, "
    "GST/tax notes, and decorative text.\n"
    "5. Maximum 100 items. Return strictly valid JSON with no markdown fences."
)

MAX_MENU_FILE_BYTES = 8 * 1024 * 1024  # 8 MB
MAX_EXTRACTED_ITEMS = 100

IMAGE_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
TEXT_MIME_TYPES = {"text/plain", "text/csv", "application/csv", "application/vnd.ms-excel"}

# Trailing OCR junk characters after a price (e.g. "220 |", "220.", "220/-'")
_TRAILING_NOISE_RE = re.compile(r"""[\s|\]\[}{'"`~^*•·,.;:!]+$""")

# Dual prices like "180 / 260" or "180/260" or "180  260" at the end of a line
_DUAL_PRICE_RE = re.compile(
    r"^(?P<name>.+?)"
    r"(?:\s*(?:[-–—:|•]+|\.{2,}|\s)\s*)"
    r"(?:₹|rs\.?|inr|¥|€|£|\$)?\s*"
    r"(?P<p1>\d{1,5}(?:\.\d{1,2})?)\s*(?:/-)?\s*"
    r"(?:/|\\|\||-|to|\s{1,4})\s*"
    r"(?:₹|rs\.?|inr|¥|€|£|\$)?\s*"
    r"(?P<p2>\d{1,5}(?:\.\d{1,2})?)\s*(?:/-)?$",
    re.IGNORECASE,
)

# Single trailing price on a menu line (forgiving of OCR currency symbols & separators)
_LINE_PRICE_RE = re.compile(
    r"^(?P<name>.+?)"
    r"(?:\s*(?:[-–—:|•=]+|\.{2,}|\s)\s*)"
    r"(?:₹|rs\.?|inr|¥|€|£|\$)?\s*"
    r"(?P<price>\d{1,5}(?:\.\d{1,2})?)\s*(?:/-)?$",
    re.IGNORECASE,
)

# Standalone price token (e.g. "₹220", "Rs. 180/-", "180/260")
_ONLY_PRICE_RE = re.compile(
    r"^(?:₹|rs\.?|inr|¥|€|£|\$)?\s*"
    r"(?P<price>\d{1,5}(?:\.\d{1,2})?)\s*(?:/-)?(?:\s*/\s*\d{1,5})?$",
    re.IGNORECASE,
)

# Two items on one wide line separated by multiple spaces (2-column OCR)
_MULTI_ITEM_SPLIT_RE = re.compile(r"(?<=\d)\s{3,}(?=[A-Za-z\u0C00-\u0C7F])")

_SKIP_HEADER_WORDS = {
    "menu",
    "price",
    "prices",
    "rate",
    "rates",
    "item",
    "items",
    "particulars",
    "description",
    "s.no",
    "sno",
    "sl.no",
    "veg",
    "non-veg",
    "non veg",
    "starters",
    "main course",
    "beverages",
    "drinks",
    "desserts",
    "biryani",
    "biryanis",
    "tiffins",
    "snacks",
    "soups",
    "chinese",
    "indian",
    "south indian",
    "north indian",
    "tandoori",
    "roti",
    "breads",
    "half",
    "full",
    "half full",
    "regular",
    "large",
    "small",
    "medium",
}


@dataclass(slots=True)
class ParsedMenuItem:
    name_en: str
    price_inr: float | None = None
    description_en: str | None = None
    name_te: str | None = None


def _clean_item_name(raw: str) -> str:
    cleaned = re.sub(r"^\s*[\d]{1,3}[.)\-:]\s*", "", raw)  # strip leading "1. " or "12) "
    cleaned = re.sub(r"^[\s|•·\-–—:*#]+", "", cleaned)
    cleaned = re.sub(r"[\s.·•\-–—:|/\\₹]+$", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:160]


def _looks_like_name(text: str) -> bool:
    if len(text) < 2:
        return False
    if text.lower() in _SKIP_HEADER_WORDS:
        return False
    # Must contain at least 2 alphabetic (English or Telugu) characters
    alpha_count = sum(1 for ch in text if ch.isalpha())
    return alpha_count >= 2


def _parse_price(raw: str | float | int | None) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        return val if 1 <= val <= 100_000 else None
    cleaned = re.sub(r"[^\d.]", "", str(raw).strip())
    if not cleaned:
        return None
    try:
        val = float(cleaned)
    except ValueError:
        return None
    return val if 1 <= val <= 100_000 else None


def parse_csv_menu(text: str) -> list[ParsedMenuItem]:
    """Parse CSV menu content (`name,price,description` or `name,name_te,price,description`)."""
    reader = csv.reader(io.StringIO(text))
    rows = [[cell.strip() for cell in row] for row in reader if any(c.strip() for c in row)]
    if not rows:
        return []

    header = [c.lower() for c in rows[0]]
    has_header = any(
        k in header
        for k in ("name", "item", "item_name", "product", "service", "price", "rate", "price_inr")
    )
    data_rows = rows[1:] if has_header else rows

    name_idx = 0
    price_idx: int | None = 1
    desc_idx: int | None = 2
    name_te_idx: int | None = None

    if has_header:
        for idx, col in enumerate(header):
            if col in ("name", "name_en", "item", "item_name", "product", "service", "title"):
                name_idx = idx
            elif col in ("name_te", "telugu", "telugu_name"):
                name_te_idx = idx
            elif col in ("price", "price_inr", "rate", "amount", "mrp", "cost"):
                price_idx = idx
            elif col in ("description", "description_en", "desc", "details", "notes"):
                desc_idx = idx

    items: list[ParsedMenuItem] = []
    seen: set[str] = set()
    for row in data_rows:
        if name_idx >= len(row):
            continue
        name = _clean_item_name(row[name_idx])
        if not _looks_like_name(name):
            continue
        price = (
            _parse_price(row[price_idx]) if price_idx is not None and price_idx < len(row) else None
        )
        desc = (
            row[desc_idx].strip()[:300]
            if desc_idx is not None and desc_idx < len(row) and row[desc_idx].strip()
            else None
        )
        name_te = (
            row[name_te_idx].strip()[:160]
            if name_te_idx is not None and name_te_idx < len(row) and row[name_te_idx].strip()
            else None
        )
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        items.append(
            ParsedMenuItem(name_en=name, name_te=name_te, price_inr=price, description_en=desc)
        )
        if len(items) >= MAX_EXTRACTED_ITEMS:
            break
    return items


def parse_text_menu(text: str) -> list[ParsedMenuItem]:
    """Parse free-form or OCR-extracted menu text into structured items + prices."""
    raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    # Expand wide 2-column lines like "Idli 40    Masala Dosa 70"
    lines: list[str] = []
    for ln in raw_lines:
        parts = _MULTI_ITEM_SPLIT_RE.split(ln)
        for p in parts:
            norm = _TRAILING_NOISE_RE.sub("", re.sub(r"\s+", " ", p).strip())
            if norm:
                lines.append(norm)

    items: list[ParsedMenuItem] = []
    seen: set[str] = set()
    unmatched_names: list[str] = []
    unmatched_prices: list[float] = []
    pending_name: str | None = None

    def _add(name: str, price: float | None, desc: str | None = None) -> None:
        key = name.lower()
        if key in seen or len(items) >= MAX_EXTRACTED_ITEMS:
            return
        seen.add(key)
        items.append(ParsedMenuItem(name_en=name, price_inr=price, description_en=desc))

    for line in lines:
        # 1. Comma-separated single line like "Masala Dosa, 70, Served with chutney"
        if "," in line and line.count(",") <= 3:
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 2 and _parse_price(parts[1]) is not None:
                name = _clean_item_name(parts[0])
                price = _parse_price(parts[1])
                desc = parts[2][:300] if len(parts) >= 3 and parts[2] else None
                if _looks_like_name(name):
                    _add(name, price, desc)
                    pending_name = None
                    continue

        # 2. Dual price line like "Chicken Biryani 180 / 260" or "Chicken Biryani 180 260"
        dm = _DUAL_PRICE_RE.match(line)
        if dm:
            name = _clean_item_name(dm.group("name"))
            p1 = _parse_price(dm.group("p1"))
            p2 = _parse_price(dm.group("p2"))
            if _looks_like_name(name) and p1 is not None and p2 is not None:
                _add(name, p1, f"Options: ₹{int(p1)} / ₹{int(p2)}")
                pending_name = None
                continue

        # 3. Single trailing price like "Chicken Biryani - ₹220" or "Chicken 65 220"
        m = _LINE_PRICE_RE.match(line)
        if m:
            name = _clean_item_name(m.group("name"))
            price = _parse_price(m.group("price"))
            if _looks_like_name(name) and price is not None:
                _add(name, price)
                pending_name = None
                continue

        # 4. Standalone price token (two-line or separate-column OCR)
        only_price = _ONLY_PRICE_RE.match(line)
        if only_price:
            price = _parse_price(only_price.group("price"))
            if price is not None:
                if pending_name:
                    _add(pending_name, price)
                    pending_name = None
                else:
                    unmatched_prices.append(price)
            continue

        # 5. Candidate dish/service name without a price on the same line
        candidate = _clean_item_name(line)
        if _looks_like_name(candidate) and len(candidate) <= 80:
            if pending_name:
                unmatched_names.append(pending_name)
            pending_name = candidate
        else:
            if pending_name:
                unmatched_names.append(pending_name)
                pending_name = None

    if pending_name:
        unmatched_names.append(pending_name)

    # 6. Column-separated OCR fallback: pair unmatched names with unmatched prices in order
    if unmatched_names and unmatched_prices:
        for name, price in zip(unmatched_names, unmatched_prices, strict=False):
            _add(name, price)

    # 7. Last resort: if OCR read dish names but could not read prices, return names with blank
    # price so the merchant can quickly fill prices in the review table instead of getting 0 items.
    if not items and unmatched_names:
        for name in unmatched_names[:MAX_EXTRACTED_ITEMS]:
            _add(name, None)

    return items


def _parse_vision_json(text_out: str) -> list[ParsedMenuItem]:
    """Parse JSON array (or {'items': [...]}) returned by a Vision LLM."""
    cleaned = text_out.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    parsed = json.loads(cleaned)
    if isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
        parsed = parsed["items"]
    items: list[ParsedMenuItem] = []
    seen: set[str] = set()
    if isinstance(parsed, list):
        for entry in parsed:
            if not isinstance(entry, dict):
                continue
            name = _clean_item_name(str(entry.get("name_en") or entry.get("name") or ""))
            if not _looks_like_name(name) or name.lower() in seen:
                continue
            seen.add(name.lower())
            price = _parse_price(entry.get("price_inr") or entry.get("price"))
            desc_raw = entry.get("description_en") or entry.get("description")
            desc = str(desc_raw).strip()[:300] if desc_raw else None
            te_raw = entry.get("name_te")
            name_te = str(te_raw).strip()[:160] if te_raw else None
            items.append(
                ParsedMenuItem(name_en=name, name_te=name_te, price_inr=price, description_en=desc)
            )
            if len(items) >= MAX_EXTRACTED_ITEMS:
                break
    return items


async def _extract_with_gemini_vision(
    image_bytes: bytes, content_type: str, settings: Settings
) -> list[ParsedMenuItem]:
    """Use Gemini Vision (server-side) to extract items and INR prices from a menu image.

    Automatically falls back across active Flash models on 404 (deprecated) or 429/503 (busy).
    """
    b64 = base64.b64encode(image_bytes).decode("ascii")
    primary = settings.ai_model or "gemini-3.8-flash"
    candidates = list(
        dict.fromkeys([primary, "gemini-3.8-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite"])
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": _VISION_MENU_PROMPT},
                    {"inline_data": {"mime_type": content_type, "data": b64}},
                ]
            }
        ],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
    }
    last_exc: Exception | None = None
    async with httpx.AsyncClient(timeout=max(settings.ai_timeout_seconds, 45.0)) as client:
        for model in candidates:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            try:
                resp = await client.post(url, params={"key": settings.ai_api_key}, json=payload)
                if resp.status_code in (404, 429, 503):
                    last_exc = httpx.HTTPStatusError(
                        f"Gemini {model} returned {resp.status_code}",
                        request=resp.request,
                        response=resp,
                    )
                    continue
                resp.raise_for_status()
                data = resp.json()
                text_out = (
                    data.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "[]")
                )
                return _parse_vision_json(text_out)
            except Exception as exc:
                last_exc = exc
                continue
    if last_exc is not None:
        raise last_exc
    return []


async def _extract_with_openai_vision(
    image_bytes: bytes, content_type: str, settings: Settings
) -> list[ParsedMenuItem]:
    """Use OpenAI / OpenAI-compatible Vision API (OpenAI, OpenRouter, Ollama, etc.)."""
    b64 = base64.b64encode(image_bytes).decode("ascii")
    base_url = (settings.ai_base_url or "https://api.openai.com/v1").rstrip("/")
    url = f"{base_url}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if settings.ai_api_key:
        headers["Authorization"] = f"Bearer {settings.ai_api_key}"
    payload = {
        "model": settings.ai_model or "gpt-4o-mini",
        "temperature": 0.1,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": _VISION_MENU_PROMPT},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{content_type};base64,{b64}"},
                    },
                ],
            }
        ],
    }
    async with httpx.AsyncClient(timeout=max(settings.ai_timeout_seconds, 30.0)) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    text_out = data.get("choices", [{}])[0].get("message", {}).get("content", "[]")
    return _parse_vision_json(text_out)


async def _run_tesseract(image_bytes: bytes, psm: str) -> str:
    try:
        proc = await asyncio.create_subprocess_exec(
            "tesseract",
            "stdin",
            "stdout",
            "--psm",
            psm,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise AppError(
            code="OCR_UNAVAILABLE",
            message=(
                "Image OCR engine is not installed on this server. "
                "Please upload a CSV/TXT file or paste menu text instead."
            ),
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from exc

    stdout, stderr = await asyncio.wait_for(proc.communicate(input=image_bytes), timeout=20.0)
    if proc.returncode != 0:
        err_msg = stderr.decode("utf-8", errors="ignore").strip()[:200]
        raise AppError(
            code="OCR_FAILED",
            message=f"Could not read text from the menu image ({err_msg or 'invalid image'}).",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    return stdout.decode("utf-8", errors="ignore")


async def _extract_best_tesseract(image_bytes: bytes) -> tuple[list[ParsedMenuItem], str]:
    """Try multiple Tesseract page segmentation modes and pick the best extraction.

    - PSM 6: uniform block (single-column menus)
    - PSM 4: single column of variable-size text (typical price lists)
    - PSM 3: fully automatic (multi-column menus)
    - PSM 11: sparse text (stylized / graphic menus)
    """
    best_items: list[ParsedMenuItem] = []
    best_text = ""
    best_score = -1

    for psm in ("6", "4", "3", "11"):
        text = await _run_tesseract(image_bytes, psm)
        items = parse_text_menu(text)
        # Prefer priced items strongly over unpriced fallback names
        priced_count = sum(1 for i in items if i.price_inr is not None)
        score = priced_count * 10 + len(items)
        if score > best_score or (score == best_score and len(text) > len(best_text)):
            best_score = score
            best_items = items
            best_text = text
        # Early exit if PSM 6 or 4 already extracted a strong set of priced items
        if priced_count >= 5:
            break

    return best_items, best_text


async def extract_menu_items(
    *,
    settings: Settings,
    file_bytes: bytes | None = None,
    filename: str | None = None,
    content_type: str | None = None,
    raw_text: str | None = None,
) -> tuple[list[ParsedMenuItem], str, str | None, str | None]:
    """Extract menu items from an uploaded file (image/CSV/TXT) or pasted raw text.

    Returns: (items, source, raw_text_preview, warning)
    """
    if file_bytes:
        if len(file_bytes) > MAX_MENU_FILE_BYTES:
            raise AppError(
                code="PAYLOAD_TOO_LARGE",
                message="Menu file must be 8 MB or smaller.",
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )
        ct = (content_type or "").lower().split(";")[0].strip()
        fname = (filename or "").lower()

        if ct in IMAGE_MIME_TYPES or fname.endswith((".jpg", ".jpeg", ".png", ".webp")):
            mime = ct if ct in IMAGE_MIME_TYPES else "image/jpeg"
            warning: str | None = None

            use_openai_compat = settings.ai_provider == "openai_compat" or bool(
                settings.ai_base_url and settings.ai_base_url.strip()
            )
            use_gemini = (
                bool(settings.ai_api_key and settings.ai_api_key.strip()) and not use_openai_compat
            )

            if use_openai_compat and (settings.ai_api_key or settings.ai_base_url):
                try:
                    items = await _extract_with_openai_vision(file_bytes, mime, settings)
                    if items:
                        return items, "llm_vision_openai", None, None
                except Exception as exc:
                    logger.warning("menu_vision_openai_failed", error=str(exc))
                    warning = (
                        f"AI Vision request failed ({type(exc).__name__}); fell back to local OCR."
                    )
            elif use_gemini:
                try:
                    items = await _extract_with_gemini_vision(file_bytes, mime, settings)
                    if items:
                        return items, "llm_vision_gemini", None, None
                except Exception as exc:
                    logger.warning("menu_vision_gemini_failed", error=str(exc))
                    warning = (
                        f"Gemini Vision request failed ({type(exc).__name__}); "
                        "fell back to local OCR."
                    )
            else:
                warning = (
                    "Using local OCR (no AI_API_KEY configured). "
                    "Add AI_API_KEY in .env for AI Vision accuracy on menu photos."
                )

            items, ocr_text = await _extract_best_tesseract(file_bytes)
            return items, "ocr_tesseract", ocr_text[:3000], warning

        if ct in TEXT_MIME_TYPES or fname.endswith((".csv", ".txt")):
            decoded = file_bytes.decode("utf-8", errors="ignore")
            if fname.endswith(".csv") or ct in ("text/csv", "application/csv"):
                items = parse_csv_menu(decoded)
                if not items:
                    items = parse_text_menu(decoded)
                return items, "csv", decoded[:3000], None
            return parse_text_menu(decoded), "text", decoded[:3000], None

        raise AppError(
            code="UNSUPPORTED_MEDIA_TYPE",
            message="Unsupported file type. Upload a JPG, PNG, WebP photo, or a CSV/TXT menu file.",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )

    if raw_text and raw_text.strip():
        return parse_text_menu(raw_text), "text", raw_text[:3000], None

    raise AppError(
        code="VALIDATION_ERROR",
        message="Please upload a menu photo/CSV file or paste your menu text.",
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
    )
