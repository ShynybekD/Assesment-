"""
Первичное наполнение справочников. Запускается один раз при старте, если
таблицы пусты. В реальной системе правила администрируются через API
(POST/PUT/DELETE /api/v1/moderation/rules), а не через этот файл — он
нужен только чтобы прототип "из коробки" имел рабочие данные для тестов.
"""
from datetime import date

from sqlalchemy.orm import Session

from app.models import ModerationRule, SynonymEntry, CatalogProduct


RESTRICTED_RULES = [
    dict(
        category="weapons",
        title="Оружие, боеприпасы и взрывчатые вещества",
        keywords=["пистолет", "автомат калашникова", "патроны", "взрывчатка", "тротил", "граната"],
        synonyms=["ствол", "волына", "стреляющая игрушка боевая"],
        action="BLOCK",
        legal_basis="Закон РК «О государственном контроле за оборотом отдельных видов оружия»",
    ),
    dict(
        category="drugs",
        title="Наркотические и психотропные вещества",
        keywords=["героин", "кокаин", "марихуана", "гашиш", "амфетамин", "соль курительная"],
        synonyms=["травка", "план", "спайс"],
        action="BLOCK",
        legal_basis="Закон РК «О наркотических средствах, психотропных веществах, прекурсорах»",
    ),
    dict(
        category="tobacco_alcohol",
        title="Табачная, никотинсодержащая и алкогольная продукция",
        keywords=["сигареты", "вейп", "жидкость для вейпа", "водка", "виски", "коньяк", "пиво"],
        synonyms=["электронка", "жижа для пода"],
        action="MANUAL_REVIEW",
        legal_basis="Кодекс РК «О здоровье народа и системе здравоохранения»",
    ),
    dict(
        category="pharma",
        title="Отдельные лекарственные средства",
        keywords=["рецептурный препарат", "антибиотик без рецепта", "сильнодействующее лекарство"],
        synonyms=[],
        action="REQUEST_DOCUMENTS",
        legal_basis="Кодекс РК «О здоровье народа», требование лицензии на фармацевтическую деятельность",
    ),
    dict(
        category="extremism",
        title="Экстремистские материалы и поддельные документы",
        keywords=["поддельный диплом", "экстремистская литература", "фальшивые документы"],
        synonyms=["корочка без экзамена"],
        action="BLOCK",
        legal_basis="Закон РК «О противодействии экстремизму»",
    ),
]

SYNONYMS = [
    ("айфон", "Apple iPhone", "ru"),
    ("пятнашка про макс", "iPhone 15 Pro Max", "ru"),
    ("құлаққап", "наушники", "kk"),
    ("беспроводные уши", "беспроводные наушники", "ru"),
    ("пылесос робот", "робот-пылесос", "ru"),
    ("флешка", "USB-накопитель", "ru"),
    ("самсунг", "Samsung", "ru"),
    ("сяоми", "Xiaomi", "ru"),
    ("ксиоми", "Xiaomi", "ru"),
]

CATALOG_REFERENCE = [
    dict(
        seller_id=None, category_id="smartphones",
        title="Смартфон Apple iPhone 15 Pro Max 256 GB, чёрный",
        normalized_title="смартфон apple iphone 15 pro max 256 gb чёрный",
        brand="Apple", model="iPhone 15 Pro Max", barcode="0195949043219", sku=None,
        attributes={"memory": "256 GB", "color": "чёрный"},
        description="Официальная эталонная запись каталога.",
        is_official_reference=True,
    ),
    dict(
        seller_id="seller-777", category_id="smartphones",
        title="Смартфон Apple iPhone 15 Pro Max 256 GB, чёрный",
        normalized_title="смартфон apple iphone 15 pro max 256 gb чёрный",
        brand="Apple", model="iPhone 15 Pro Max", barcode="0195949043219", sku="APL-IP15PM-256-BLK-OLD",
        attributes={"memory": "256 GB", "color": "чёрный"},
        description="Существующее объявление продавца seller-777 (для проверки CATALOG_DUPLICATE).",
        is_official_reference=False,
    ),
    dict(
        seller_id="seller-001", category_id="smartphones",
        title="Айфон 15 про макс черный память 256",
        normalized_title="айфон 15 про макс черный память 256",
        brand="Apple", model="iPhone 15 Pro Max", barcode=None, sku="APL-IP15PM-256-BLK-DUP",
        attributes={"memory": "256 GB", "color": "черный"},
        description="Более старое объявление того же продавца seller-001 (для SAME_SELLER_DUPLICATE).",
        is_official_reference=False,
    ),
]


def run_seed(db: Session) -> None:
    if db.query(ModerationRule).count() == 0:
        for r in RESTRICTED_RULES:
            db.add(ModerationRule(valid_from=date.today(), version=1, is_active=True, **r))

    if db.query(SynonymEntry).count() == 0:
        for term, normalized, lang in SYNONYMS:
            db.add(SynonymEntry(term=term, normalized=normalized, language=lang, source="manual", confidence=0.95))

    if db.query(CatalogProduct).count() == 0:
        for c in CATALOG_REFERENCE:
            db.add(CatalogProduct(**c))

    db.commit()
