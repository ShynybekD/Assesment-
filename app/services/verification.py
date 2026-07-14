"""
Product Verification Service (требование 4.5 ТЗ).

Реализовано как MOCK поверх внутреннего справочника CatalogProduct с
is_official_reference=True — это допустимо по ТЗ (п. 11: "может быть
реализовано... через mock-интерфейс с описанием будущей интеграции").

Точка расширения: замените тело `_lookup_external_sources()` на реальные
вызовы (сайт производителя / каталоги / поисковые API / API маркетплейсов).
Остальной код (verify_product) менять не нужно — интерфейс стабилен.

Важно (п. 15 ТЗ): отсутствие товара в открытых источниках НЕ считается
доказательством того, что товара не существует — при "не найдено" сервис
возвращает verified=False с note и низким confidence, что должно приводить
к MANUAL_REVIEW в Decision Engine, а не к отклонению.
"""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import CatalogProduct


def _lookup_external_sources(brand: str | None, model: str | None, barcode: str | None) -> dict | None:
    """
    MOCK внешнего источника. В реальной интеграции здесь были бы запросы к:
      - официальному сайту производителя (напр. apple.com/kz)
      - открытым каталогам (напр. GS1 barcode registry по barcode)
      - поисковым системам / крупным маркетплейсам как доп. сигнал
    Возвращает None, если ничего не найдено (не путать с "товар не существует").
    """
    return None  # заглушка: реальный HTTP-клиент подключается здесь


def verify_product(db: Session, brand: str | None, model: str | None,
                    barcode: str | None = None, sku: str | None = None) -> dict:
    checked_at = datetime.now(timezone.utc).isoformat()

    query = db.query(CatalogProduct).filter(CatalogProduct.is_official_reference.is_(True))
    ref = None
    if barcode:
        ref = query.filter(CatalogProduct.barcode == barcode).first()
    if not ref and brand and model:
        ref = query.filter(
            CatalogProduct.brand.ilike(brand), CatalogProduct.model.ilike(model)
        ).first()

    if ref:
        matched, conflicting = [], []
        if brand and ref.brand and brand.lower() == ref.brand.lower():
            matched.append("brand")
        if model and ref.model and model.lower() == ref.model.lower():
            matched.append("model")
        return {
            "verified": True,
            "officialName": ref.title,
            "matchedAttributes": matched,
            "conflictingAttributes": conflicting,
            "sources": ["internal_reference_catalog"],
            "checkedAt": checked_at,
            "confidence": 0.95,
            "note": "Найдено во внутреннем эталонном справочнике (mock внешних источников).",
        }

    external = _lookup_external_sources(brand, model, barcode)
    if external:
        return external

    return {
        "verified": False,
        "officialName": None,
        "matchedAttributes": [],
        "conflictingAttributes": [],
        "sources": [],
        "checkedAt": checked_at,
        "confidence": 0.3,
        "note": (
            "Товар не найден в доступных источниках. Это НЕ является доказательством "
            "несуществования товара — требуется ручная модерация."
        ),
    }
