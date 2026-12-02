"""Let the market's model desk propose synonyms for the lexicon; code decides what is kept.

The customer words the catalog does not carry (build_lexicon.py lists them, e.g. 세탁세제 91 uses) go to the model with
the lexicon's own product terms. It answers {customer word: product term} for the words that name a product. A
proposal is kept only when the term is a real lexicon term or group head, the word is not a general word, and the
word is not already known; each kept one records the time and the source. Runs inside a forged tool (wholesale_ops
op=lexicon_refresh), the only place holding the shop's market token the desk accepts.
"""
import json
import re
import time
import urllib.request

from . import lexicon

MAX_WORDS = 40


def _complete(kit, prompt):
    body = {"model": "market", "max_tokens": 800, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(kit.market.rstrip("/") + "/llm/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"authorization": "Bearer " + kit.token("shop"),
                                          "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as response:
        return json.load(response)["choices"][0]["message"].get("content") or ""


def prompt_for(words, terms):
    return ("한국 동네 시장의 상품 사전을 정리합니다. 아래 '손님 단어'는 손님 글에 자주 나오지만 상품 목록에 그대로는 없는 말입니다. "
            "이 중 상품 이름(또는 그 동의어·다른 표기)인 단어만 골라, 같은 상품을 뜻하는 '상품 용어' 하나에 연결하세요. "
            "상품 용어는 반드시 아래 목록에서 그대로 고릅니다. 동사·형용사·가게 이름·결제 용어·일반 명사는 빼세요. "
            "JSON 객체 하나만 답하세요. 예: {\"달걀\": \"계란\"}\n"
            f"손님 단어: {', '.join(words)}\n상품 용어: {', '.join(terms)}")


def validate(proposals, body, stop):
    """Keep {word: head} pairs that map a Hangul customer word to a known product term."""
    heads = set(body.get("terms") or ()) | set(lexicon.GROUPS)
    known = set(lexicon.VARIANT) | set(body.get("terms") or ()) | set(lexicon.LEARNED)
    kept = {}
    for word, head in (proposals or {}).items():
        if (isinstance(word, str) and isinstance(head, str) and re.fullmatch(r"[가-힣]{2,8}", word)
                and head in heads and word not in known and word not in stop and word != head):
            kept[word] = head
    return kept


def refresh(kit, now=None):
    from build_lexicon import STOP
    now = int(now or time.time())
    body = json.loads(lexicon.HERE.read_text(encoding="utf-8"))
    words = list((body.get("unmatched_customer_words") or {}))[:MAX_WORDS]
    terms = sorted(set(body.get("terms") or ()) | set(lexicon.GROUPS))
    if not words:
        return {"action": "nothing_to_learn"}
    answer = _complete(kit, prompt_for(words, terms))
    match = re.search(r"\{.*\}", answer, re.S)
    try:
        proposals = json.loads(match.group(0)) if match else {}
    except ValueError:
        proposals = {}
    kept = validate(proposals, body, STOP)
    try:
        learned = json.loads(lexicon.LEARNED_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        learned = {}
    for word, head in kept.items():
        learned[word] = {"head": head, "at": now, "by": "market model desk"}
    lexicon.LEARNED_FILE.parent.mkdir(parents=True, exist_ok=True)
    lexicon.LEARNED_FILE.write_text(json.dumps(learned, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"action": "learned", "proposed": len(proposals), "kept": kept,
            "rejected": sorted(set(proposals) - set(kept))[:20]}
