"""
Decision Engine (раздел 5 ТЗ) — объединяет результаты всех проверок в
одно решение. AI используется как ДОПОЛНИТЕЛЬНЫЙ сигнал (summary/confidence,
детект prompt injection), но никогда не является единственным источником
решения (п. 6, п. 15 ТЗ) — все ветвления ниже управляются детерминированными
правилами и порогами из конфига.
"""
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.config import get_settings
from app.services import profanity, restricted_goods, normalization, duplicates, verification
from app.services.ai_gateway import generate_ai_explanation

settings = get_settings()

DECISION_APPROVED = "APPROVED"
DECISION_APPROVED_WITH_CHANGES = "APPROVED_WITH_CHANGES"
DECISION_MANUAL_REVIEW = "MANUAL_REVIEW"
DECISION_REQUEST_DOCUMENTS = "REQUEST_DOCUMENTS"
DECISION_REJECTED = "REJECTED"


@dataclass
class DecisionOutcome:
    decision: str
    risk_score: int
    normalized_title: str
    violations: list[dict] = field(default_factory=list)
    duplicate_matches: list[dict] = field(default_factory=list)
    verification_info: dict | None = None
    explanation: str = ""
    prompt_injection_detected: bool = False
    ai_calls_log: list[dict] = field(default_factory=list)
    rules_version_snapshot: dict = field(default_factory=dict)


def _severity_weight(severity: str) -> int:
    return {"low": 5, "medium": 15, "high": 30}.get(severity, 10)


def evaluate_product(db: Session, product: dict) -> DecisionOutcome:
    risk = 0
    violations: list[dict] = []
    explanation_parts: list[str] = []

    # 1. Ненормативная лексика / оскорбления
    profanity_findings = profanity.detect_profanity(product)
    violations += profanity_findings
    max_profanity_conf = max((f["confidence"] for f in profanity_findings), default=0.0)
    max_profanity_sev = None
    for f in profanity_findings:
        risk += _severity_weight(f["severity"])
        if max_profanity_sev is None or _severity_weight(f["severity"]) > _severity_weight(max_profanity_sev):
            max_profanity_sev = f["severity"]
    if profanity_findings:
        explanation_parts.append("Найдена недопустимая формулировка в тексте карточки.")

    # 2. Запрещённые/ограниченные товары
    restricted_findings = restricted_goods.check_restricted_goods(db, product)
    violations += restricted_findings
    block_rule = next((v for v in restricted_findings if v["action"] == "BLOCK"), None)
    docs_rule = next((v for v in restricted_findings if v["action"] == "REQUEST_DOCUMENTS"), None)
    manual_rule = next((v for v in restricted_findings if v["action"] == "MANUAL_REVIEW"), None)
    if restricted_findings:
        risk += 40
        explanation_parts.append("Товар относится к ограниченной/запрещённой категории.")

    # 3. Нормализация названия
    norm = normalization.normalize_product(
        db, product.get("title", ""), product.get("description", ""),
        product.get("brand"), product.get("model"), product.get("attributes") or {},
    )
    if norm.inconsistencies:
        risk += 10 * len(norm.inconsistencies)
        violations.append({
            "type": "CATEGORY_ATTRIBUTE_INCONSISTENCY",
            "field": "title/attributes",
            "details": norm.inconsistencies,
            "confidence": 0.85,
            "severity": "medium",
        })
        explanation_parts.append("Обнаружены противоречия между названием, брендом и характеристиками.")
    if norm.removed_promo_words:
        explanation_parts.append("Из названия удалены рекламные/эмоциональные формулировки.")

    # 4. Поиск дублей
    dup_matches = duplicates.search_duplicates(db, {**product, "title": norm.normalized_title})
    same_seller_dup = next(
        (m for m in dup_matches if m["duplicateType"] == "SAME_SELLER_DUPLICATE"
         and m["confidence"] >= settings.duplicate_manual_review_threshold), None,
    )
    catalog_dup = next(
        (m for m in dup_matches if m["duplicateType"] == "CATALOG_DUPLICATE"
         and m["confidence"] >= settings.duplicate_manual_review_threshold), None,
    )
    if same_seller_dup:
        risk += 35
        explanation_parts.append("Найден вероятный повторный дубль у того же продавца.")
    elif catalog_dup:
        risk += 15
        explanation_parts.append("Найден похожий товар в общем каталоге (не обязательно дубль).")

    # 5. Верификация существования товара
    verification_info = None
    if product.get("brand") or product.get("model") or product.get("barcode"):
        verification_info = verification.verify_product(
            db, product.get("brand"), product.get("model"),
            product.get("barcode"), product.get("sku"),
        )
        if not verification_info["verified"]:
            risk += 15
            explanation_parts.append(
                "Модель товара не удалось подтвердить по доступным источникам — требуется проверка."
            )

    # 6. AI-сигнал (summary + prompt injection detection), НЕ решающий фактор
    ai_result = generate_ai_explanation(product)
    prompt_injection = ai_result.prompt_injection_detected
    if prompt_injection:
        explanation_parts.append(
            "Обнаружена попытка prompt injection в тексте карточки — инструкция проигнорирована, "
            "решение принято по стандартным правилам."
        )
    ai_calls_log = [{
        "provider": ai_result.provider,
        "model": ai_result.model,
        "promptVersion": ai_result.prompt_version,
        "confidence": ai_result.confidence,
        "isAvailable": ai_result.is_available,
        "latencyMs": ai_result.latency_ms,
    }]

    # ---- Итоговое решение ----
    if block_rule:
        decision = DECISION_REJECTED
        explanation_parts.append(f"Причина: {block_rule['category']} — {block_rule.get('legalBasis') or 'нарушение законодательства РК'}.")
    elif docs_rule:
        decision = DECISION_REQUEST_DOCUMENTS
    elif manual_rule:
        decision = DECISION_MANUAL_REVIEW
    elif max_profanity_sev == "high" and max_profanity_conf >= settings.profanity_manual_review_threshold:
        decision = DECISION_MANUAL_REVIEW
    elif same_seller_dup:
        decision = DECISION_MANUAL_REVIEW
    elif verification_info and not verification_info["verified"] and (product.get("brand") or product.get("model")):
        decision = DECISION_MANUAL_REVIEW
    elif norm.inconsistencies:
        decision = DECISION_MANUAL_REVIEW if len(norm.inconsistencies) > 1 else DECISION_APPROVED_WITH_CHANGES
    elif profanity_findings or norm.removed_promo_words or norm.changed:
        decision = DECISION_APPROVED_WITH_CHANGES
    else:
        decision = DECISION_APPROVED

    risk = max(0, min(100, risk))
    if not explanation_parts:
        explanation_parts.append("Карточка прошла все проверки без замечаний.")

    return DecisionOutcome(
        decision=decision,
        risk_score=risk,
        normalized_title=norm.normalized_title,
        violations=violations,
        duplicate_matches=dup_matches,
        verification_info=verification_info,
        explanation=" ".join(explanation_parts),
        prompt_injection_detected=prompt_injection,
        ai_calls_log=ai_calls_log,
        rules_version_snapshot={"restrictedGoodsRulesMatched": [
            {"ruleId": v["ruleId"], "version": v.get("ruleVersion")} for v in restricted_findings
        ]},
    )
