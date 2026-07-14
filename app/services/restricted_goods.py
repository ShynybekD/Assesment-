"""
Restricted Goods Service (требование 4.2 ТЗ).

Правила НЕ зашиты в код — читаются из таблицы moderation_rules (см. models.py
и seed_data.py). Каждое правило содержит keywords/synonyms, действие
(BLOCK/MANUAL_REVIEW/REQUEST_DOCUMENTS), правовое основание и версию.
Проверка выполняется по названию, описанию, бренду, модели, категории и
атрибутам, с деобфускацией текста для ловли обхода фильтров.
"""
from datetime import date

from sqlalchemy.orm import Session

from app.models import ModerationRule
from app.services.text_utils import deobfuscate


def _searchable_text(product: dict) -> str:
    parts = [
        product.get("title", ""),
        product.get("description", ""),
        product.get("brand", "") or "",
        product.get("model", "") or "",
        product.get("categoryId", "") or "",
    ]
    attrs = product.get("attributes") or {}
    for v in attrs.values():
        if isinstance(v, str):
            parts.append(v)
    return deobfuscate(" ".join(parts))


def _active_rules(db: Session) -> list[ModerationRule]:
    today = date.today()
    rules = db.query(ModerationRule).filter(ModerationRule.is_active.is_(True)).all()
    return [r for r in rules if r.valid_from <= today and (r.valid_to is None or r.valid_to >= today)]


def check_restricted_goods(db: Session, product: dict) -> list[dict]:
    text = _searchable_text(product)
    violations = []

    for rule in _active_rules(db):
        terms = list(rule.keywords or []) + list(rule.synonyms or [])
        for term in terms:
            term_norm = deobfuscate(term)
            if not term_norm:
                continue
            if term_norm in text:
                confidence = 0.9 if term_norm in text.split() or f" {term_norm} " in f" {text} " else 0.75
                violations.append({
                    "type": "RESTRICTED_GOODS",
                    "ruleId": rule.id,
                    "category": rule.category,
                    "matchedTerm": term,
                    "action": rule.action,
                    "legalBasis": rule.legal_basis,
                    "ruleVersion": rule.version,
                    "confidence": round(confidence, 2),
                })
                break  # одного совпадения по правилу достаточно, не дублируем
    return violations
