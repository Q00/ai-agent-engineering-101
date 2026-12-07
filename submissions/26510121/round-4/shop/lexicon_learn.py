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
import urllib.error
import urllib.request
from pathlib import Path

from . import lexicon

MAX_WORDS = 40
# 12/7: the desk refused every call since 12/3 and the error was reported only as "HTTPError", 23 times a day (the
# dashboard asks hourly). A refusal now says its status and reason, and pauses further calls: 6 h, doubling to 48 h.
# The reason turned out to be a rule (403 not_the_kit: the desk serves only the kit's agent loop), which pauses for
# good; the hourly lexicon rebuild from customer posts (build_lexicon, no model) goes on.
DESK_STATE = Path(".runtime") / "wholesale_ops" / "lexicon-desk.json"
PAUSE_FIRST = 6 * 3600
PAUSE_MAX = 48 * 3600


def desk_paused(now, path=None):
    """The pause record while the desk is paused, else None (also read by dashboard_watch before it asks)."""
    try:
        state = json.loads((path or DESK_STATE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return state if now < state.get("until", 0) else None


def _record_failure(now, error, reason):
    try:
        failures = json.loads(DESK_STATE.read_text(encoding="utf-8")).get("failures", 0) + 1
    except (OSError, ValueError):
        failures = 1
    until = now + min(PAUSE_MAX, PAUSE_FIRST * 2 ** (failures - 1))
    if "not_the_kit" in reason:     # market rule, not an outage: the desk answers only the kit's agent loop (12/7)
        until = now + 10 ** 9
    DESK_STATE.parent.mkdir(parents=True, exist_ok=True)
    DESK_STATE.write_text(json.dumps({"failures": failures, "at": now, "until": until, "error": error,
                                      "reason": reason}, ensure_ascii=False), encoding="utf-8")
    return {"ok": False, "error": "model_desk_refused", "status": error, "reason": reason, "paused_until": until}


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
    paused = desk_paused(now)
    if paused:
        return {"action": "paused", "until": paused["until"], "status": paused.get("error"),
                "reason": paused.get("reason")}
    try:
        answer = _complete(kit, prompt_for(words, terms))
    except urllib.error.HTTPError as error:
        return _record_failure(now, f"HTTP {error.code}", error.read(300).decode("utf-8", "replace").strip())
    except (OSError, ValueError, KeyError, IndexError, TypeError) as error:   # URLError, timeout, odd body
        return _record_failure(now, type(error).__name__, str(error)[:300])
    DESK_STATE.unlink(missing_ok=True)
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
