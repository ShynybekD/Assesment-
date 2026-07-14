"""
Утилиты для нормализации текста: приведение смешанной латиницы/кириллицы,
раскрытие "маскировки" (замена букв цифрами/символами, разбивка пробелами),
транслитерация ru<->kk<->en. Используются Profanity и Restricted Goods
сервисами, чтобы ловить обфусцированные слова (требование 4.1, 4.2).
"""
import re
import unicodedata

# Латинские символы, визуально похожие на кириллические (частый приём обхода фильтров)
_LATIN_TO_CYRILLIC_LOOKALIKE = {
    "a": "а", "e": "е", "o": "о", "p": "р", "c": "с", "x": "х", "y": "у",
    "k": "к", "m": "м", "h": "н", "t": "т", "b": "в", "n": "п", "u": "и",
    "i": "і",
}

# Частая замена букв цифрами/символами ("l33t"-стиль), в т.ч. в русском тексте
_LEET_MAP = {
    "0": "о", "1": "и", "3": "е", "4": "ч", "5": "s", "7": "т", "@": "а",
    "$": "с", "!": "и", "*": "", "#": "", "+": "т",
}

_PUNCT_RE = re.compile(r"[\.\-_/\\|,:;'\"`~^]+")
_MULTI_SPACE_RE = re.compile(r"\s+")


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def deobfuscate(text: str) -> str:
    """
    Приводит текст к "развёрнутому" виду для поиска запрещённых слов:
    - схлопывает разделители между буквами одного слова ("х   у   й" -> "худ")
    - заменяет цифры/символы на похожие буквы
    - заменяет латинские буквы-омоглифы на кириллические внутри слов, где
      встречается смешение алфавитов
    Возвращает текст в нижнем регистре.
    """
    t = text.lower()

    # убрать пробелы/дефисы/точки, вставленные ВНУТРИ слов ради обхода фильтра:
    # "с у к а" -> "сука"; делаем это по всему тексту консервативно —
    # схлопываем последовательности из одиночных букв, разделённых пробелами
    t = re.sub(r"(?<=\b\w)\s+(?=\w\b)", "", t)

    # заменить leet-символы
    t = "".join(_LEET_MAP.get(ch, ch) for ch in t)

    # заменить латинские омоглифы внутри "смешанных" слов на кириллицу
    def _fix_word(word: str) -> str:
        has_cyr = any("а" <= ch <= "я" or ch == "ё" for ch in word)
        has_lat = any("a" <= ch <= "z" for ch in word)
        if has_cyr and has_lat:
            return "".join(_LATIN_TO_CYRILLIC_LOOKALIKE.get(ch, ch) for ch in word)
        return word

    t = " ".join(_fix_word(w) for w in t.split())

    t = _PUNCT_RE.sub(" ", t)
    t = _MULTI_SPACE_RE.sub(" ", t).strip()
    return t


def normalize_whitespace(text: str) -> str:
    return _MULTI_SPACE_RE.sub(" ", text).strip()


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zа-яё0-9]+", text.lower())


# Простейшая карта транслитерации казахских специфичных букв в латиницу/кириллицу-приближение,
# используется только для расширения совпадений в словаре синонимов, не для официальных нужд.
KAZAKH_SPECIFIC_LETTERS = set("әғқңөұүһі")


def has_mixed_alphabets(text: str) -> bool:
    has_cyr = bool(re.search(r"[а-яё]", text.lower()))
    has_lat = bool(re.search(r"[a-z]", text.lower()))
    return has_cyr and has_lat
