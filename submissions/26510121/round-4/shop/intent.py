"""Compact inquiry intents curated from the food-fit audit."""

import unicodedata


SOURCE = "research/results/food_fit_audit.json"
READY = ("바로먹", "완제품", "데워먹", "전자레인지", "즉석")
INGREDIENT = ("조리재료", "요리재료", "양념", "소스", "재료만", "직접만들")

# Mentions suggest useful disambiguation questions. They are not sale probabilities.
SEEDS = (
    ("비빔밥", "bibimbap", "바로 드실 완제품을 찾으세요, 아니면 비빔밥 재료를 찾으세요?"),
    ("덮밥", "rice_meal", "바로 드실 완제품을 찾으세요, 아니면 조리할 재료를 찾으세요?"),
    ("컵밥", "rice_meal", "바로 드실 완제품을 찾으세요, 아니면 조리할 재료를 찾으세요?"),
    ("떡볶이", "tteokbokki", "데워 드실 완제품을 찾으세요, 아니면 요리할 떡이나 소스를 찾으세요?"),
    ("청국장", "cheonggukjang", "바로 드실 청국장을 찾으세요, 아니면 끓일 재료를 찾으세요?"),
    ("피자", "pizza", "데워 드실 완제품을 찾으세요, 아니면 만들 재료를 찾으세요?"),
    ("치킨", "chicken", "조리된 치킨을 찾으세요, 아니면 조리할 닭고기를 찾으세요?"),
    ("국물", "soup", "바로 드실 국이나 탕을 찾으세요, 아니면 육수나 재료를 찾으세요?"),
)


def detect_form(text):
    query = "".join(ch for ch in unicodedata.normalize("NFKC", text).casefold() if ch.isalnum())
    ready = any(flag in query for flag in READY)
    ingredient = any(flag in query for flag in INGREDIENT)
    # Negation, contrast and mixed mentions go to explicit clarification.
    if ready == ingredient or any(flag in query for flag in ("아니", "말고", "않", "싫")):
        return None
    return "ready" if ready else "ingredient"
