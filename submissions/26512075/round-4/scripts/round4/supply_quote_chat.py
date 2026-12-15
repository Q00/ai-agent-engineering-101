"""Submission addition: dispatch mini app chat and scheduled checks to the forged quote tool."""
import asyncio
import re


# Submission: only a complete operator command can create a payable reservation.
PURCHASE_PREFIX = re.compile(r"^(?:입고|매입)\s*예약")
PURCHASE = re.compile(r"(?:입고|매입)\s*예약\s+(G[0-9a-f]{8})\s+([1-3])\s*개\s+총액\s*상한\s+"
                      r"([1-9][0-9]{0,4}|[1-9][0-9]?,[0-9]{3})(?:\s*(?:credits|크레딧))?", re.I)


def reserve_chat(text, request_id, toolbox):
    match = PURCHASE.fullmatch(text)
    if not match or int(match[3].replace(",", "")) > 50000:
        return {"reply": "입고 예약에는 SKU, 수량(1~3개), 수수료 포함 총액 상한(1~50,000 credits)이 필요합니다. "
                         "형식: 입고 예약 SKU 1개 총액상한 12000"}
    if not isinstance(request_id, str) or not re.fullmatch("[0-9a-f]{32}", request_id):
        return {"reply": "예약 번호를 확인할 수 없습니다. 상점 미니앱을 새로고침해 주세요."}
    if "supply_buy" in toolbox.tools:
        out = toolbox.run("supply_buy", "call", {"mode": "reserve", "sku": "G" + match[1][1:].lower(),
                          "qty": int(match[2]), "max_total": int(match[3].replace(",", "")), "request_id": request_id})
        result = out.get("result") if out.get("ok") else None
        if isinstance(result, dict) and isinstance(result.get("reply"), str):
            return result
    return {"reply": "입고 예약 접수를 확인할 수 없습니다. 같은 조건으로 다시 요청해 주세요."}


def is_supply_quote(text):
    compact = "".join(text.lower().split())
    return ("견적" in compact and any(word in compact for word in ("입고", "도매", "매입견적"))
            or "견적만조회" in compact)


# Submission: a new quote needs this turn's market result. An explicit question
# about a previous quote can still use the dated conversation history.
def requests_current_quote(text):
    if "견적" not in text or re.search(r"취소|조회하지|조회\s*말|견적.{0,12}(?:하지\s*마|필요\s*없)", text):
        return False
    if re.search(r"다시|새로|지금|현재|오늘|최신|재조회", text):
        return True
    return not re.search(r"(?:어제|지난번|이전|앞서|직전|전날|지난|마지막).{0,16}견적.{0,20}(?:얼마였|뭐였|얼마[예에]|보여|알려|기록|내역)", text)


def explicit_quote_args(text):
    # Recovery after a model tries to reuse a price. Pack sizes such as 2개입
    # do not specify the requested number of packs.
    if re.search(r"[~～]|또는|아니면|말고|취소", text):
        return None
    skus = {sku.lower() for sku in re.findall(r"(?<![A-Za-z0-9])G[0-9a-f]{8}(?![A-Za-z0-9])", text, re.I)}
    amounts = re.findall(r"(?<![0-9.,+-])([0-9]{1,2})\s*(?:개|세트|팩|포|병)(?!입)", text)
    if not amounts:
        amounts = re.findall(r"수량\s*([0-9]{1,2})(?![0-9.,])", text)
    if len(skus) == len(amounts) == 1 and 1 <= int(amounts[0]) <= 20:
        return {"sku": "G" + skus.pop()[1:], "qty": int(amounts[0])}
    return None


def poll_quote_queue(toolbox, say, tool="supply_quote"):
    if tool not in toolbox.tools:
        return 60
    # A timer tick isn't a user tool selection. Use the same sandbox without updating tool-choice stats.
    out = toolbox.run(tool, "call", {"mode": "process" if tool == "supply_buy" else "poll"})
    if not out.get("ok") or not isinstance(out.get("result"), dict):
        return 30
    result = out["result"]
    notice = result.get("notice")
    if not notice:
        return max(0, min(60, result.get("wait", 60)))
    notice_id = ("supply-buy:" if tool == "supply_buy" else "") + notice["id"]
    # Submission: associate deferred quotes with the same mini app conversation after restart.
    if not say("agent", notice["message"], notice_id=notice_id, conversation=notice.get("user")):
        return 30
    ack = toolbox.run(tool, "call", {"mode": "ack", "id": notice["id"]})
    return 0 if ack.get("ok") and not (ack.get("result") or {}).get("error") else 30


async def quote_worker(toolbox, say, wake, tool="supply_quote", queue_file=None):
    while True:
        wake.clear()
        try:
            delay = 60 if queue_file and not queue_file.exists() else await asyncio.to_thread(poll_quote_queue, toolbox, say, tool)
        except (OSError, KeyError, TypeError, ValueError):
            delay = 30
        if delay:
            try:
                await asyncio.wait_for(wake.wait(), timeout=delay)
            except asyncio.TimeoutError:
                pass
