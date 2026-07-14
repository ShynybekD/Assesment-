from datetime import date, datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


# ---------- Входная товарная карточка ----------

class ProductAttributes(BaseModel):
    model_config = {"extra": "allow"}


class ProductCardIn(BaseModel):
    sellerId: Optional[str] = None
    categoryId: str
    title: str
    description: str
    brand: Optional[str] = None
    model: Optional[str] = None
    price: float
    currency: Optional[str] = "KZT"
    barcode: Optional[str] = None
    sku: Optional[str] = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    images: list[str] = Field(default_factory=list)

    @field_validator("title", "description")
    @classmethod
    def not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Поле не может быть пустым")
        return v

    @field_validator("price")
    @classmethod
    def price_positive(cls, v: float) -> float:
        if v < 0:
            raise ValueError("Цена не может быть отрицательной")
        return v


# ---------- Профанити ----------

class ProfanityViolation(BaseModel):
    type: str = "PROFANITY"
    field: str
    fragment: str
    confidence: float
    severity: str  # low | medium | high
    suggestion: Optional[str] = None


# ---------- Запрещённые товары ----------

class RestrictedViolation(BaseModel):
    type: str = "RESTRICTED_GOODS"
    ruleId: str
    category: str
    matchedTerm: str
    action: str  # BLOCK | MANUAL_REVIEW | REQUEST_DOCUMENTS
    legalBasis: Optional[str] = None
    confidence: float


# ---------- Нормализация ----------

class NormalizationResult(BaseModel):
    originalTitle: str
    normalizedTitle: str
    detectedBrand: Optional[str] = None
    detectedModel: Optional[str] = None
    detectedType: Optional[str] = None
    attributesExtracted: dict[str, Any] = Field(default_factory=dict)
    removedPromoWords: list[str] = Field(default_factory=list)
    inconsistencies: list[str] = Field(default_factory=list)
    changed: bool = False


class NormalizeRequestIn(BaseModel):
    title: str
    description: Optional[str] = ""
    categoryId: Optional[str] = None
    brand: Optional[str] = None
    model: Optional[str] = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    language: Optional[str] = None


# ---------- Дубли ----------

class DuplicateMatch(BaseModel):
    productId: str
    duplicateType: str  # EXACT_DUPLICATE | SAME_SELLER_DUPLICATE | CATALOG_DUPLICATE | VARIANT
    confidence: float
    matchedFields: list[str] = Field(default_factory=list)
    differingAttributes: list[str] = Field(default_factory=list)


class DuplicateSearchIn(BaseModel):
    sellerId: Optional[str] = None
    categoryId: Optional[str] = None
    title: str
    brand: Optional[str] = None
    model: Optional[str] = None
    barcode: Optional[str] = None
    sku: Optional[str] = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class DuplicateSearchResult(BaseModel):
    duplicateFound: bool
    matches: list[DuplicateMatch] = Field(default_factory=list)


# ---------- Верификация ----------

class VerificationResult(BaseModel):
    verified: bool
    officialName: Optional[str] = None
    matchedAttributes: list[str] = Field(default_factory=list)
    conflictingAttributes: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    checkedAt: datetime
    confidence: float
    note: str = ""


# ---------- Итоговое решение ----------

class ModerationResult(BaseModel):
    moderationId: str
    decision: str
    riskScore: int
    normalizedTitle: Optional[str] = None
    violations: list[dict[str, Any]] = Field(default_factory=list)
    duplicate: Optional[DuplicateSearchResult] = None
    verification: Optional[VerificationResult] = None
    explanation: str
    promptInjectionDetected: bool = False
    createdAt: datetime


# ---------- Правила ----------

class ModerationRuleIn(BaseModel):
    category: str
    title: str
    description: Optional[str] = ""
    keywords: list[str] = Field(default_factory=list)
    synonyms: list[str] = Field(default_factory=list)
    action: str  # BLOCK | MANUAL_REVIEW | REQUEST_DOCUMENTS
    legalBasis: Optional[str] = ""
    language: Optional[str] = "any"
    validFrom: Optional[date] = None
    validTo: Optional[date] = None

    @field_validator("action")
    @classmethod
    def action_valid(cls, v: str) -> str:
        allowed = {"BLOCK", "MANUAL_REVIEW", "REQUEST_DOCUMENTS"}
        if v not in allowed:
            raise ValueError(f"action должен быть одним из {allowed}")
        return v


class ModerationRuleOut(BaseModel):
    id: str
    category: str
    title: str
    description: str
    keywords: list[str]
    synonyms: list[str]
    action: str
    legalBasis: str
    language: str
    version: int
    isActive: bool
    validFrom: date
    validTo: Optional[date] = None

    model_config = {"from_attributes": True}
