"""
Кеширование повторных проверок (нефункциональное требование ТЗ, раздел 9).
Если задан REDIS_URL — используется Redis. Иначе — простой in-memory
TTL-кеш процесса (достаточно для прототипа/тестов, задокументировано в
README как допущение).
"""
import hashlib
import json
import time

from app.config import get_settings

settings = get_settings()

_memory_store: dict[str, tuple[float, str]] = {}
_redis_client = None

if settings.redis_url:
    try:
        import redis as redis_lib
        _redis_client = redis_lib.from_url(settings.redis_url, decode_responses=True)
        _redis_client.ping()
    except Exception:
        _redis_client = None  # деградация к in-memory при недоступности Redis


def make_cache_key(namespace: str, payload: dict) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return f"{namespace}:{digest}"


def cache_get(key: str) -> dict | None:
    if _redis_client is not None:
        val = _redis_client.get(key)
        return json.loads(val) if val else None

    entry = _memory_store.get(key)
    if not entry:
        return None
    expires_at, value = entry
    if time.time() > expires_at:
        _memory_store.pop(key, None)
        return None
    return json.loads(value)


def cache_set(key: str, value: dict, ttl: int | None = None) -> None:
    ttl = ttl or settings.cache_ttl_seconds
    serialized = json.dumps(value, ensure_ascii=False, default=str)
    if _redis_client is not None:
        _redis_client.setex(key, ttl, serialized)
    else:
        _memory_store[key] = (time.time() + ttl, serialized)
