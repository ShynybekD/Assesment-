import uuid
from datetime import datetime, date

from sqlalchemy import (
    Column, String, Float, Integer, Boolean, DateTime, Date, Text, JSON, ForeignKey
)
from sqlalchemy.orm import relationship

from app.database import Base


def gen_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


class ModerationRule(Base):
    """
    Правило запрещённых/ограниченных товаров.
    Хранится в БД (не в коде), поддерживает версионирование и даты действия
    — см. требование 4.2 ТЗ.
    """
    __tablename__ = "moderation_rules"

    id = Column(String, primary_key=True, default=lambda: gen_id("rule"))
    category = Column(String, nullable=False, index=True)          # напр. "weapons", "drugs", "tobacco"
    title = Column(String, nullable=False)
    description = Column(Text, default="")
    keywords = Column(JSON, default=list)       # ключевые слова/жаргон/искажения
    synonyms = Column(JSON, default=list)       # синонимы на ru/kk/en
    action = Column(String, nullable=False)     # BLOCK | MANUAL_REVIEW | REQUEST_DOCUMENTS
    legal_basis = Column(Text, default="")      # правовое основание (НПА РК)
    language = Column(String, default="any")
    version = Column(Integer, default=1)
    is_active = Column(Boolean, default=True)
    valid_from = Column(Date, default=date.today)
    valid_to = Column(Date, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SynonymEntry(Base):
    """Словарь синонимов/сленга/сокращений (требование 4.4)."""
    __tablename__ = "synonym_entries"

    id = Column(String, primary_key=True, default=lambda: gen_id("syn"))
    term = Column(String, nullable=False, index=True)
    normalized = Column(String, nullable=False)
    language = Column(String, default="ru")     # ru | kk | en
    category = Column(String, nullable=True)
    source = Column(String, default="manual")   # manual | ai_suggested | catalog
    confidence = Column(Float, default=1.0)
    created_at = Column(DateTime, default=datetime.utcnow)


class CatalogProduct(Base):
    """
    Внутренний справочник товаров — используется как источник для
    ProductVerificationService (мок внешних источников, п. 4.5 ТЗ) и как
    база для поиска дублей (п. 4.6).
    """
    __tablename__ = "catalog_products"

    id = Column(String, primary_key=True, default=lambda: gen_id("product"))
    seller_id = Column(String, index=True, nullable=True)
    category_id = Column(String, index=True)
    title = Column(String)
    normalized_title = Column(String, index=True)
    brand = Column(String, index=True)
    model = Column(String, index=True)
    barcode = Column(String, index=True, nullable=True)
    sku = Column(String, index=True, nullable=True)
    attributes = Column(JSON, default=dict)
    description = Column(Text, default="")
    is_official_reference = Column(Boolean, default=False)  # эталонная запись каталога/производителя
    created_at = Column(DateTime, default=datetime.utcnow)


class ModerationRecord(Base):
    """Результат модерации карточки — п. 5 ТЗ, используется Audit Service."""
    __tablename__ = "moderation_records"

    id = Column(String, primary_key=True, default=lambda: gen_id("mod"))
    seller_id = Column(String, index=True, nullable=True)
    input_payload = Column(JSON)
    decision = Column(String, index=True)
    risk_score = Column(Integer)
    normalized_title = Column(String, nullable=True)
    violations = Column(JSON, default=list)
    duplicate_info = Column(JSON, nullable=True)
    verification_info = Column(JSON, nullable=True)
    explanation = Column(Text, default="")
    rules_version_snapshot = Column(JSON, default=dict)  # версии правил, применённых к решению
    ai_calls_log = Column(JSON, default=list)             # модель, версия промпта, confidence
    prompt_injection_detected = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class AuditLog(Base):
    """Общий журнал аудита (изменение правил, повторные проверки и т.д.)."""
    __tablename__ = "audit_logs"

    id = Column(String, primary_key=True, default=lambda: gen_id("audit"))
    entity_type = Column(String)   # rule | moderation | synonym
    entity_id = Column(String)
    action = Column(String)        # created | updated | deleted
    actor = Column(String, default="system")
    details = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)
