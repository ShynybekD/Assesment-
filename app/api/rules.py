from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ModerationRule
from app.schemas import ModerationRuleIn, ModerationRuleOut
from app.services.audit import log_audit_event

router = APIRouter(prefix="/api/v1/moderation/rules", tags=["rules"])


def _to_out(rule: ModerationRule) -> ModerationRuleOut:
    return ModerationRuleOut(
        id=rule.id, category=rule.category, title=rule.title, description=rule.description or "",
        keywords=rule.keywords or [], synonyms=rule.synonyms or [], action=rule.action,
        legalBasis=rule.legal_basis or "", language=rule.language, version=rule.version,
        isActive=rule.is_active, validFrom=rule.valid_from, validTo=rule.valid_to,
    )


@router.get("", response_model=list[ModerationRuleOut])
def list_rules(category: str | None = None, active_only: bool = False, db: Session = Depends(get_db)):
    q = db.query(ModerationRule)
    if category:
        q = q.filter(ModerationRule.category == category)
    if active_only:
        q = q.filter(ModerationRule.is_active.is_(True))
    return [_to_out(r) for r in q.all()]


@router.post("", response_model=ModerationRuleOut, status_code=201)
def create_rule(payload: ModerationRuleIn, db: Session = Depends(get_db)):
    from datetime import date
    rule = ModerationRule(
        category=payload.category, title=payload.title, description=payload.description or "",
        keywords=payload.keywords, synonyms=payload.synonyms, action=payload.action,
        legal_basis=payload.legalBasis or "", language=payload.language or "any",
        valid_from=payload.validFrom or date.today(), valid_to=payload.validTo,
        version=1, is_active=True,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    log_audit_event(db, "rule", rule.id, "created", {"category": rule.category, "action": rule.action})
    return _to_out(rule)


@router.put("/{rule_id}", response_model=ModerationRuleOut)
def update_rule(rule_id: str, payload: ModerationRuleIn, db: Session = Depends(get_db)):
    rule = db.get(ModerationRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Правило не найдено")

    for field, value in [
        ("category", payload.category), ("title", payload.title),
        ("description", payload.description or ""), ("keywords", payload.keywords),
        ("synonyms", payload.synonyms), ("action", payload.action),
        ("legal_basis", payload.legalBasis or ""), ("language", payload.language or "any"),
        ("valid_from", payload.validFrom or rule.valid_from), ("valid_to", payload.validTo),
    ]:
        setattr(rule, field, value)
    rule.version += 1  # версионирование правил при изменении

    db.commit()
    db.refresh(rule)
    log_audit_event(db, "rule", rule.id, "updated", {"newVersion": rule.version})
    return _to_out(rule)


@router.delete("/{rule_id}", status_code=204)
def delete_rule(rule_id: str, db: Session = Depends(get_db)):
    rule = db.get(ModerationRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Правило не найдено")
    rule.is_active = False  # мягкое удаление — сохраняем историю для аудита
    db.commit()
    log_audit_event(db, "rule", rule.id, "deleted")
    return None
