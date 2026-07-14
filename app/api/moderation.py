from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.cache import make_cache_key, cache_get, cache_set
from app.database import get_db
from app.models import ModerationRecord
from app.schemas import ProductCardIn, ModerationResult, DuplicateSearchResult, VerificationResult
from app.services.decision_engine import evaluate_product
from app.services.audit import save_moderation_record

router = APIRouter(prefix="/api/v1/moderation", tags=["moderation"])


def _to_result(record: ModerationRecord) -> ModerationResult:
    dup_info = record.duplicate_info or {}
    ver_info = record.verification_info
    return ModerationResult(
        moderationId=record.id,
        decision=record.decision,
        riskScore=record.risk_score,
        normalizedTitle=record.normalized_title,
        violations=record.violations or [],
        duplicate=DuplicateSearchResult(
            duplicateFound=bool(dup_info.get("matches")),
            matches=dup_info.get("matches", []),
        ) if dup_info else None,
        verification=VerificationResult(**ver_info) if ver_info else None,
        explanation=record.explanation,
        promptInjectionDetected=record.prompt_injection_detected,
        createdAt=record.created_at,
    )


@router.post("/products", response_model=ModerationResult)
def moderate_product(payload: ProductCardIn, db: Session = Depends(get_db)):
    product = payload.model_dump()

    cache_key = make_cache_key("moderation", product)
    cached = cache_get(cache_key)
    if cached:
        cached["fromCache"] = True
        return cached

    outcome = evaluate_product(db, product)
    record = save_moderation_record(db, product, outcome)
    result = _to_result(record)

    cache_set(cache_key, result.model_dump(mode="json"))
    return result


@router.get("/{moderation_id}", response_model=ModerationResult)
def get_moderation_result(moderation_id: str, db: Session = Depends(get_db)):
    record = db.get(ModerationRecord, moderation_id)
    if not record:
        raise HTTPException(status_code=404, detail="Результат модерации не найден")
    return _to_result(record)
