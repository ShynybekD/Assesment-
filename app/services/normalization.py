"""
Product Normalization Service (требование 4.3 ТЗ).

Определяет тип товара, бренд, модель и характеристики, убирает рекламные
и эмоциональные формулировки, приводит название к единому виду:
"<Тип> <Бренд> <Модель> <ключевые характеристики>, <цвет>".

Комбинирует словари (бренды/типы/цвета), синонимы (services.synonyms) и,
опционально, AI Gateway для сложных/нестандартных формулировок.
"""
import re
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.services.synonyms import load_synonym_map, apply_synonyms
from app.services.text_utils import normalize_whitespace

# Рекламные/эмоциональные слова и маркеры, которые нужно удалить из названия
_PROMO_PATTERNS = [
    r"\bсрочно\b", r"\bлучш\w*\b", r"\bдешев\w*\b", r"\bскидк\w*\b",
    r"\bакци\w*\b", r"\bновинк\w*\b", r"\bсупер\w*\b", r"\bхит\b",
    r"\bторг\w*\b", r"\bуника\w*\b", r"!+", r"\d{2,3}%\s*скидка",
]

# Известные бренды -> официальное написание
_BRANDS = {
    "apple": "Apple", "айфон": "Apple", "iphone": "Apple",
    "samsung": "Samsung", "самсунг": "Samsung",
    "xiaomi": "Xiaomi", "сяоми": "Xiaomi", "ксиоми": "Xiaomi",
}

# Типы товара по ключевым словам
_PRODUCT_TYPES = {
    "iphone": "Смартфон", "айфон": "Смартфон", "смартфон": "Смартфон",
    "телефон": "Смартфон",
    "наушники": "Наушники", "құлаққап": "Наушники",
    "пылесос": "Пылесос",
    "флешка": "USB-накопитель", "usb-накопитель": "USB-накопитель",
}

_MODEL_RE = re.compile(
    r"(iphone\s*\d{1,2}\s*(pro\s*max|pro|plus|mini)?|"
    r"galaxy\s*[a-z]?\d{1,3}|redmi\s*[a-z0-9]+)",
    re.IGNORECASE,
)

_MEMORY_RE = re.compile(r"(\d{2,4})\s*(gb|гб|тб|tb)", re.IGNORECASE)

_COLOR_WORDS = {
    "черный": "чёрный", "чёрный": "чёрный", "белый": "белый",
    "синий": "синий", "красный": "красный", "зеленый": "зелёный",
    "зелёный": "зелёный", "серый": "серый", "золотой": "золотой",
}


@dataclass
class NormalizationOutcome:
    original_title: str
    normalized_title: str
    detected_brand: str | None = None
    detected_model: str | None = None
    detected_type: str | None = None
    attributes_extracted: dict = field(default_factory=dict)
    removed_promo_words: list = field(default_factory=list)
    inconsistencies: list = field(default_factory=list)
    changed: bool = False


def _strip_promo(text: str) -> tuple[str, list[str]]:
    removed = []
    result = text
    for pattern in _PROMO_PATTERNS:
        matches = re.findall(pattern, result, flags=re.IGNORECASE)
        if matches:
            removed.extend(m if isinstance(m, str) else m[0] for m in matches)
            result = re.sub(pattern, " ", result, flags=re.IGNORECASE)
    return normalize_whitespace(result), removed


def _detect_brand(text: str, given_brand: str | None) -> str | None:
    low = text.lower()
    for key, official in _BRANDS.items():
        if key in low:
            return official
    if given_brand:
        return _BRANDS.get(given_brand.lower(), given_brand)
    return None


def _detect_type(text: str) -> str | None:
    low = text.lower()
    for key, official in _PRODUCT_TYPES.items():
        if key in low:
            return official
    return None


def _detect_model(text: str, given_model: str | None) -> str | None:
    m = _MODEL_RE.search(text)
    if m:
        model_raw = m.group(0)
        model_raw = re.sub(r"\s+", " ", model_raw).strip()
        # официальный регистр для iPhone
        model_raw = re.sub(r"iphone", "iPhone", model_raw, flags=re.IGNORECASE)
        model_raw = re.sub(r"\bpro max\b", "Pro Max", model_raw, flags=re.IGNORECASE)
        model_raw = re.sub(r"\bpro\b", "Pro", model_raw, flags=re.IGNORECASE)
        model_raw = re.sub(r"\bplus\b", "Plus", model_raw, flags=re.IGNORECASE)
        model_raw = re.sub(r"\bmini\b", "Mini", model_raw, flags=re.IGNORECASE)
        return model_raw
    return given_model


def _detect_color(text: str, attrs: dict) -> str | None:
    low = text.lower()
    for key, official in _COLOR_WORDS.items():
        if key in low:
            return official
    attr_color = attrs.get("color") or attrs.get("цвет")
    if isinstance(attr_color, str):
        return _COLOR_WORDS.get(attr_color.lower(), attr_color)
    return None


def _detect_memory(text: str, attrs: dict) -> str | None:
    m = _MEMORY_RE.search(text)
    if m:
        return f"{m.group(1)} GB" if "gb" in m.group(2).lower() or "гб" in m.group(2).lower() else f"{m.group(1)} TB"
    attr_mem = attrs.get("memory") or attrs.get("память")
    return attr_mem if isinstance(attr_mem, str) else None


def normalize_product(db: Session, title: str, description: str = "",
                       brand: str | None = None, model: str | None = None,
                       attributes: dict | None = None) -> NormalizationOutcome:
    attributes = attributes or {}
    synonym_map = load_synonym_map(db)

    working_text, synonyms_applied = apply_synonyms(title, synonym_map)
    working_text, promo_removed = _strip_promo(working_text)

    detected_brand = _detect_brand(f"{title} {description}", brand)
    detected_type = _detect_type(f"{title} {description}")
    detected_model = _detect_model(f"{title} {description}", model)
    detected_color = _detect_color(f"{title} {description}", attributes)
    detected_memory = _detect_memory(f"{title} {description}", attributes)

    parts = []
    if detected_type:
        parts.append(detected_type)
    if detected_brand:
        parts.append(detected_brand)
    if detected_model:
        parts.append(detected_model)

    extra = []
    if detected_memory:
        extra.append(detected_memory)
    head = " ".join(parts)
    tail_bits = []
    if extra:
        tail_bits.append(", ".join(extra))
    normalized = head
    if tail_bits:
        normalized += " " + " ".join(tail_bits)
    if detected_color:
        normalized = normalized.rstrip(",") + f", {detected_color}"
    normalized = normalize_whitespace(normalized) or normalize_whitespace(working_text)

    inconsistencies = []
    if brand and detected_brand and brand.strip().lower() != detected_brand.strip().lower():
        inconsistencies.append(
            f"Бренд в поле brand ('{brand}') не совпадает с брендом, определённым по названию ('{detected_brand}')"
        )
    attr_memory = attributes.get("memory") or attributes.get("память")
    if attr_memory and detected_memory and str(attr_memory).lower().replace(" ", "") != detected_memory.lower().replace(" ", ""):
        inconsistencies.append(
            f"Объём памяти в атрибутах ('{attr_memory}') не совпадает со значением в названии ('{detected_memory}')"
        )

    changed = normalize_whitespace(title) != normalized

    return NormalizationOutcome(
        original_title=title,
        normalized_title=normalized,
        detected_brand=detected_brand,
        detected_model=detected_model,
        detected_type=detected_type,
        attributes_extracted={
            k: v for k, v in {
                "memory": detected_memory, "color": detected_color,
            }.items() if v
        },
        removed_promo_words=promo_removed,
        inconsistencies=inconsistencies,
        changed=changed,
    )
