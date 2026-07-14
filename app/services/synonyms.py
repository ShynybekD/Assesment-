"""
Синонимы и альтернативные названия (требование 4.4 ТЗ).
Словарь хранится в БД (SynonymEntry), расширяется без изменения кода.
Каждая запись хранит язык, категорию, источник и уровень доверия.
"""
from sqlalchemy.orm import Session

from app.models import SynonymEntry


def load_synonym_map(db: Session) -> dict[str, str]:
    entries = db.query(SynonymEntry).all()
    return {e.term.lower(): e.normalized for e in entries}


def apply_synonyms(text: str, synonym_map: dict[str, str]) -> tuple[str, list[str]]:
    """Заменяет известные синонимы/сленг в тексте на нормализованные значения."""
    applied = []
    words = text.split()
    # сначала пробуем многословные ключи (напр. "пятнашка про макс")
    multi_keys = sorted((k for k in synonym_map if " " in k), key=len, reverse=True)
    lowered = text.lower()
    for key in multi_keys:
        if key in lowered:
            lowered = lowered.replace(key, synonym_map[key].lower())
            applied.append(key)

    out_words = []
    for w in lowered.split():
        w_clean = w.strip(".,!?")
        if w_clean in synonym_map:
            out_words.append(synonym_map[w_clean])
            applied.append(w_clean)
        else:
            out_words.append(w)
    result = " ".join(out_words)
    return result, applied
