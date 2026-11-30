import re

# Порядок важен: сначала более длинные и специфичные шаблоны
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
CARD = re.compile(r"\b(?:\d[ -]?){15}\d\b")                 # 16 цифр банковской карты
PASSPORT = re.compile(r"\b\d{2}\s?\d{2}\s?\d{6}\b")         # серия и номер: 45 12 345678
PHONE = re.compile(r"(?:\+7|8)[\s\-()]*\d{3}[\s\-()]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}")


def mask_personal_data(text):
    """Заменяет email, карты, паспорта и телефоны на метки. ФИО не трогаем."""
    text = EMAIL.sub("[EMAIL]", text)
    text = CARD.sub("[КАРТА]", text)
    text = PASSPORT.sub("[ПАСПОРТ]", text)
    text = PHONE.sub("[ТЕЛЕФОН]", text)
    return text
