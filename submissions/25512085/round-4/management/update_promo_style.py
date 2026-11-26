"""Build a draft-only revision from the pinned Aquarium promo worker."""

import hashlib
import re
import sys
from pathlib import Path

BASE_SHA = "6160ce76aaeffc6a11b7f0816c8293c925c90da95ee90ac25126c9ae425bb79c"

PROMPT = '''SYSTEM_PROMPT = """온종일마트 홍보글의 첫 문장만 작성하세요.
주어진 마을 날씨를 재치 있는 동네 마트 인사로 표현하세요.
한국어 한 줄, 60자 이내. 안내 문장이나 상품·가격·수량·배송·응답 시간·영업시간은 쓰지 마세요.
이모지는 하나까지 허용합니다. 날씨가 없으면 날씨를 지어내지 마세요."""'''

FUNCTION = r'''def generate_copy(village, featured, total_units):
    if not featured:
        return "", "no_verified_display_stock", None
    weather = village.get("weather")
    openers = {
        "비": "☔ 우산은 접고, 장바구니는 펴세요!",
        "눈": "❄️ 눈송이는 소복하게, 장바구니는 알뜰하게!",
        "맑음": "☀️ 햇살 좋은 날, 장바구니도 가볍게 출발!",
        "흐림": "☁️ 하늘은 흐려도 장보기 기분은 맑게!",
        "바람이 셈": "🍃 바람은 씽씽, 장바구니는 야무지게!",
    }
    opening = openers.get(weather, "🛒 오늘 장바구니에는 뭘 담아볼까요?")
    api_key = load_gemini_key()
    engine, iid = "weather_template", None
    allowed_weather = {"비": "비", "눈": "눈", "맑음": "햇살", "흐림": "흐", "바람이 셈": "바람"}
    cue = allowed_weather.get(weather)
    if api_key and cue:
        try:
            from google import genai
            interaction = genai.Client(api_key=api_key).interactions.create(
                model="gemini-3.8-flash", system_instruction=SYSTEM_PROMPT, input=f"마을 날씨: {weather}",
            )
            candidate = (interaction.output_text or "").strip()
            bad = ("초", "즉시", "24시간", "최저가", "품절", "결제", "원", "크레딧", "배송", "할인", "무료", "보장", "지금 주문")
            if (10 <= len(candidate) <= 60 and cue in candidate and len(candidate.splitlines()) == 1
                    and not any(x in candidate for x in bad)
                    and not any(x.isdigit() or x in "<>@`#[]" for x in candidate)):
                opening, engine, iid = candidate, "gemini-3.8-flash", interaction.id
        except Exception:
            pass  # Use only the verified weather template if generation fails.
    items = [f"• {x['short']} ({x['sku']}) — {x['qty']}개" for x in featured[:5]]
    closing = "상품명과 수량을 말씀해 주세요. 주문 전에 판매 가능 수량과 가격을 확인해 드릴게요."
    return "\n".join([opening + " 온종일마트입니다!", "", "공개 진열 기준", *items, "", closing]), engine, iid


'''


def build(raw):
    if hashlib.sha256(raw).hexdigest() != BASE_SHA:
        raise ValueError("Aquarium worker changed; review before replacing")
    text = raw.decode("utf-8")
    text, n = re.subn(r'SYSTEM_PROMPT = """.*?"""', lambda _: PROMPT, text, flags=re.S)
    if n != 1:
        raise ValueError("unexpected prompt")
    text, n = re.subn(r"^def generate_copy\(.*?(?=^def run_once\()", lambda _: FUNCTION,
                      text, flags=re.S | re.M)
    if n != 1:
        raise ValueError("unexpected generator")
    compile(text, "<candidate>", "exec")
    return text.encode("utf-8")


if __name__ == "__main__":
    source, target = map(Path, sys.argv[1:])
    with target.open("xb") as f:
        f.write(build(source.read_bytes()))
