"""
Profanity Detection Service (требование 4.1 ТЗ).

Подход: гибрид словаря корней (стемов) ненормативной лексики/оскорблений +
деобфускация текста (text_utils.deobfuscate) для ловли маскировки, замены
букв цифрами, смешения алфавитов и написания через пробелы.

Список стемов — сокращённый демонстрационный набор. В проде должен храниться
в БД/справочнике и расширяться модераторами без изменения кода (по аналогии
с ModerationRule). Для прототипа вынесен в константу с пометкой TODO.
"""
import re
from dataclasses import dataclass

from app.services.text_utils import deobfuscate, has_mixed_alphabets

# Стемы явной нецензурной лексики (сокращённо, для демонстрации механизма).
# severity=high
_PROFANITY_STEMS_HIGH = ["хуй", "хуе", "хер", "пизд", "ебат", "ебал", "ебан", "муда", "сука", "блят", "бляд"]

# Оскорбления/грубые формулировки без мата — severity=medium
_INSULT_STEMS_MEDIUM = ["идиот", "дебил", "тупой", "урод", "кретин", "мошенник", "обманщик", "лохотрон"]

# Безопасные слова-исключения, которые не должны триггерить срабатывание
# (снижают false positive, напр. "сухарь" не должно матчиться на "хуй" — стем короткий,
# поэтому проверяем границы слова, а не просто substring).
_WORD_BOUNDARY = re.compile(r"\b\w+\b")


@dataclass
class ProfanityFinding:
    field: str
    fragment: str
    matched_stem: str
    confidence: float
    severity: str


def _scan_text(field: str, raw_text: str) -> list[ProfanityFinding]:
    if not raw_text:
        return []

    findings: list[ProfanityFinding] = []
    deob = deobfuscate(raw_text)
    words = _WORD_BOUNDARY.findall(deob)
    mixed = has_mixed_alphabets(raw_text)

    for stem in _PROFANITY_STEMS_HIGH:
        for w in words:
            if stem in w:
                confidence = 0.95 if w == stem or deob != raw_text.lower() else 0.9
                if mixed:
                    confidence = min(0.98, confidence + 0.03)
                findings.append(ProfanityFinding(
                    field=field, fragment=w, matched_stem=stem,
                    confidence=round(confidence, 2), severity="high",
                ))

    for stem in _INSULT_STEMS_MEDIUM:
        for w in words:
            if stem in w:
                findings.append(ProfanityFinding(
                    field=field, fragment=w, matched_stem=stem,
                    confidence=0.8, severity="medium",
                ))

    return findings


def _suggest_replacement(field: str) -> str:
    if field == "title":
        return "Название товара без оскорбительных формулировок и лишних эмоциональных слов."
    return "По вопросам о товаре свяжитесь с продавцом через чат маркетплейса."


def detect_profanity(product: dict) -> list[dict]:
    """
    Проверяет title, description и attributes на ненормативную лексику
    и оскорбления. Возвращает список нарушений в формате из ТЗ (п. 4.1).
    Низкая уверенность НЕ приводит к автоматической блокировке — это
    обеспечивается на уровне Decision Engine, здесь только выявление.
    """
    findings: list[ProfanityFinding] = []
    findings += _scan_text("title", product.get("title", ""))
    findings += _scan_text("description", product.get("description", ""))

    attrs = product.get("attributes") or {}
    for key, value in attrs.items():
        if isinstance(value, str):
            findings += _scan_text(f"attributes.{key}", value)

    violations = []
    seen = set()
    for f in findings:
        dedup_key = (f.field, f.matched_stem)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        violations.append({
            "type": "PROFANITY",
            "field": f.field,
            "fragment": f.fragment,
            "confidence": f.confidence,
            "severity": f.severity,
            "suggestion": _suggest_replacement(f.field),
        })
    return violations
