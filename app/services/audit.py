"""Audit Service (архитектурный блок 10 ТЗ) — история проверок и изменений правил."""
from sqlalchemy.orm import Session

from app.models import ModerationRecord, AuditLog
from app.services.decision_engine import DecisionOutcome


def save_moderation_record(db: Session, product: dict, outcome: DecisionOutcome) -> ModerationRecord:
    record = ModerationRecord(
        seller_id=product.get("sellerId"),
        input_payload=product,
        decision=outcome.decision,
        risk_score=outcome.risk_score,
        normalized_title=outcome.normalized_title,
        violations=outcome.violations,
        duplicate_info={"matches": outcome.duplicate_matches},
        verification_info=outcome.verification_info,
        explanation=outcome.explanation,
        rules_version_snapshot=outcome.rules_version_snapshot,
        ai_calls_log=outcome.ai_calls_log,
        prompt_injection_detected=outcome.prompt_injection_detected,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def log_audit_event(db: Session, entity_type: str, entity_id: str, action: str, details: dict | None = None, actor: str = "system") -> None:
    entry = AuditLog(entity_type=entity_type, entity_id=entity_id, action=action, actor=actor, details=details or {})
    db.add(entry)
    db.commit()
