"""Заглушка модели. Позже заменим на обученную (TF-IDF или LSTM).

Интерфейс останется тем же: predict(text) -> (код подразделения, срочно, уверенность).
"""

MODEL_VERSION = "stub-v0"

KEYWORDS = {
    "POLICE": ["краж", "украл", "хулиган", "шум", "драк", "соседи", "избива", "угрожа"],
    "GIBDD": ["дтп", "штраф", "пдд", "светофор", "авари", "водител", "парковк"],
    "MIGRATION": ["паспорт", "регистрац", "прописк", "гражданств", "миграц"],
    "CYBER": ["мошенник", "фишинг", "из банка", "код из смс", "перевести деньги", "взлом"],
    "ECONOMIC": ["взятк", "коррупц", "хищени", "откат", "вознаграждени"],
    "INTERNAL": ["сотрудник полиции", "участков", "нагруб", "инспектор", "превысил полномочия"],
}

URGENT_WORDS = [
    "прямо сейчас", "убивают", "убьют", "избива", "пропал", "пропала", "пропали",
    "угрожает", "оружие", "нож", "помогите", "пострадавш", "истекает кровью",
]


def predict(text):
    text = text.lower()

    best_code = "OTHER"
    best_hits = 0
    for code, words in KEYWORDS.items():
        hits = 0
        for word in words:
            if word in text:
                hits += 1
        if hits > best_hits:
            best_code = code
            best_hits = hits

    if best_hits == 0:
        confidence = 0.3                       # ничего не нашли, модель не уверена
    else:
        confidence = min(0.5 + 0.2 * best_hits, 0.95)

    urgent = False
    for word in URGENT_WORDS:
        if word in text:
            urgent = True

    return best_code, urgent, round(confidence, 2)
