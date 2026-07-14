"""
Duplicate Detection Service (требование 4.6 ТЗ).

Три уровня поиска:
  1. EXACT   — совпадение barcode/sku, либо (brand+model+ключевые атрибуты)
  2. FUZZY   — нечёткое совпадение названия (опечатки, порядок слов, языки,
               единицы измерения) через rapidfuzz
  3. SEMANTIC — сравнение "смысла" описаний. Полноценные embeddings в
               прототипе заменены на TF-IDF/cosine (лёгкая реализация без
               внешних сетевых зависимостей) — см. README, раздел
               "Допущения". AI Gateway может быть подключён вместо этого
               модуля без изменения интерфейса (см. ai_gateway.py).

Дополнительно различает:
  - дубль у ТОГО ЖЕ продавца (SAME_SELLER_DUPLICATE, повторное объявление)
  - дубль в общем каталоге у ДРУГОГО продавца (CATALOG_DUPLICATE)
  - разные модификации одного товара по памяти/цвету/размеру (VARIANT,
    не считается полным дублем)
"""
import math
import re
from collections import Counter

from rapidfuzz import fuzz
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import CatalogProduct

settings = get_settings()

_VARIANT_ATTR_KEYS = {"memory", "color", "size", "capacity", "комплектация", "память", "цвет", "размер"}


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zа-яё0-9]+", (text or "").lower())


def _tfidf_cosine(text_a: str, text_b: str, corpus_texts: list[str]) -> float:
    """Простая TF-IDF + косинусное сходство без внешних ML-зависимостей."""
    docs = corpus_texts + [text_a, text_b]
    tokenized = [_tokenize(d) for d in docs]
    df = Counter()
    for toks in tokenized:
        for t in set(toks):
            df[t] += 1
    n_docs = len(tokenized)

    def vectorize(tokens: list[str]) -> dict[str, float]:
        tf = Counter(tokens)
        vec = {}
        for term, count in tf.items():
            idf = math.log((n_docs + 1) / (df[term] + 1)) + 1
            vec[term] = count * idf
        return vec

    va = vectorize(tokenized[-2])
    vb = vectorize(tokenized[-1])
    common = set(va) & set(vb)
    dot = sum(va[t] * vb[t] for t in common)
    norm_a = math.sqrt(sum(v * v for v in va.values())) or 1e-9
    norm_b = math.sqrt(sum(v * v for v in vb.values())) or 1e-9
    return dot / (norm_a * norm_b)


def _norm_attr_value(v: str) -> str:
    # "чёрный"/"черный" и подобные написания через ё/е не должны считаться разными вариантами
    return v.lower().strip().replace("ё", "е").replace(" ", "")


def _attrs_differ(a: dict, b: dict) -> list[str]:
    diffs = []
    keys = (set(a or {}) | set(b or {})) & _VARIANT_ATTR_KEYS
    for k in keys:
        va, vb = _norm_attr_value(str((a or {}).get(k, ""))), _norm_attr_value(str((b or {}).get(k, "")))
        if va and vb and va != vb:
            diffs.append(k)
    return diffs


def search_duplicates(db: Session, candidate: dict) -> list[dict]:
    matches = []
    candidates_pool: list[CatalogProduct] = db.query(CatalogProduct).filter(
        CatalogProduct.category_id == candidate.get("categoryId")
    ).all() if candidate.get("categoryId") else db.query(CatalogProduct).all()

    cand_title = candidate.get("title", "")
    cand_barcode = candidate.get("barcode")
    cand_sku = candidate.get("sku")
    cand_brand = (candidate.get("brand") or "").lower()
    cand_model = (candidate.get("model") or "").lower()
    cand_attrs = candidate.get("attributes") or {}
    cand_seller = candidate.get("sellerId")

    corpus = [p.title or "" for p in candidates_pool]

    for p in candidates_pool:
        matched_fields = []
        duplicate_type = None
        confidence = 0.0

        # --- EXACT ---
        if cand_barcode and p.barcode and cand_barcode == p.barcode:
            matched_fields.append("barcode")
            confidence = 0.99
        elif cand_sku and p.sku and cand_sku == p.sku:
            matched_fields.append("sku")
            confidence = 0.97
        elif cand_brand and cand_model and p.brand and p.model and \
                cand_brand == p.brand.lower() and cand_model == p.model.lower():
            matched_fields += ["brand", "model"]
            confidence = 0.9

        # --- FUZZY (если ещё не поймали exact) ---
        if confidence == 0.0:
            fuzzy_score = fuzz.token_sort_ratio(cand_title.lower(), (p.title or "").lower()) / 100
            if fuzzy_score >= settings.duplicate_fuzzy_threshold:
                matched_fields.append("title(fuzzy)")
                confidence = fuzzy_score

        # --- SEMANTIC (если всё ещё нет уверенного совпадения) ---
        if confidence < settings.duplicate_semantic_threshold:
            sem_score = _tfidf_cosine(cand_title, p.title or "", corpus)
            if sem_score >= settings.duplicate_semantic_threshold:
                matched_fields.append("description(semantic)")
                confidence = max(confidence, sem_score)

        if confidence == 0.0:
            continue

        diffs = _attrs_differ(cand_attrs, p.attributes or {})

        if diffs:
            duplicate_type = "VARIANT"
            confidence = min(confidence, 0.6)  # это модификация, а не полный дубль
        elif cand_seller and p.seller_id and cand_seller == p.seller_id:
            duplicate_type = "SAME_SELLER_DUPLICATE"
        else:
            duplicate_type = "CATALOG_DUPLICATE"

        matches.append({
            "productId": p.id,
            "duplicateType": duplicate_type,
            "confidence": round(confidence, 2),
            "matchedFields": matched_fields,
            "differingAttributes": diffs,
        })

    matches.sort(key=lambda m: m["confidence"], reverse=True)
    return matches[:10]
