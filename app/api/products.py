from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.cache import make_cache_key, cache_get, cache_set
from app.database import get_db
from app.schemas import (
    DuplicateSearchIn, DuplicateSearchResult, DuplicateMatch,
    NormalizeRequestIn, NormalizationResult,
)
from app.services import duplicates, normalization

router = APIRouter(prefix="/api/v1/products", tags=["products"])


@router.post("/duplicates/search", response_model=DuplicateSearchResult)
def search_duplicates(payload: DuplicateSearchIn, db: Session = Depends(get_db)):
    cache_key = make_cache_key("duplicates", payload.model_dump())
    cached = cache_get(cache_key)
    if cached:
        return cached

    matches = duplicates.search_duplicates(db, payload.model_dump())
    result = DuplicateSearchResult(
        duplicateFound=bool(matches),
        matches=[DuplicateMatch(**m) for m in matches],
    )
    cache_set(cache_key, result.model_dump(mode="json"))
    return result


@router.post("/normalize", response_model=NormalizationResult)
def normalize_product(payload: NormalizeRequestIn, db: Session = Depends(get_db)):
    cache_key = make_cache_key("normalize", payload.model_dump())
    cached = cache_get(cache_key)
    if cached:
        return cached

    outcome = normalization.normalize_product(
        db, payload.title, payload.description or "", payload.brand, payload.model, payload.attributes,
    )
    result = NormalizationResult(
        originalTitle=outcome.original_title,
        normalizedTitle=outcome.normalized_title,
        detectedBrand=outcome.detected_brand,
        detectedModel=outcome.detected_model,
        detectedType=outcome.detected_type,
        attributesExtracted=outcome.attributes_extracted,
        removedPromoWords=outcome.removed_promo_words,
        inconsistencies=outcome.inconsistencies,
        changed=outcome.changed,
    )
    cache_set(cache_key, result.model_dump(mode="json"))
    return result
