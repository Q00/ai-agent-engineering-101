import time
"""Native tool composition shared by the short action entry points."""
import re
from pathlib import Path
import runpy

TOOL_NAME = 'note'


def _call(name, args, kit):
    run_tool = runpy.run_path(f"toolsrc/{name}/logic.py")["run"]
    return getattr(run_tool, "native", run_tool)(args, kit)


def _supply_context(text):
    source = Path("toolsrc/look/logic.py")
    if source.is_file():
        return runpy.run_path(str(source))["append_supply"](text, source=TOOL_NAME)
    marker = "공급 시각 자료 없음"
    return text[:799 - len(marker)] + "\n" + marker


def _reply(*facts, error=None, details=None):
    head = "OK" if not error else f"FAIL: {' '.join(str(error).split())[:180]}"
    summary = " / ".join(facts)[:485] or "확인된 변화 0건"
    pointer = f"\n상세 {details}" if details else ""
    return _supply_context(f"{head}\n{summary}{pointer}")


def _request(args, kit):
    # The model can choose these values. Fixtures and original tool flags are
    # accepted only in runner tests through the injected test callable.
    if TOOL_NAME == "buy":
        items = args.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= 12:
            return _reply(error='items에 매입할 sku와 qty를 1~12종 넣을 수 있습니다.')
        if any(not isinstance(row, dict) or type(row.get("qty")) is not int or
               not 1 <= row["qty"] <= 12 or not isinstance(row.get("sku"), str) or
               not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", row["sku"]) for row in items):
            return _reply(error="각 품목의 sku와 수량 1~12개 확인")
        selected = {row["sku"]: row["qty"] for row in items}
        if len(selected) != len(items):
            return _reply(error="같은 SKU를 한 항목으로 합칠 수 있습니다.")
        result = _call("restock", {"selected": selected}, kit)
        if result.get("open") is False:
            return _reply(error="공급 창 닫힘", details="data/restock.json")
        log = result.get("log", [])
        bought = sum(row.get("bought", 0) for row in log
                     if type(row.get("code")) is int and 200 <= row["code"] < 300)
        paid = sum(row.get("paid", 0) for row in log)
        errors = [row.get("skip") or f"HTTP {row.get('code', '?')}" for row in log
                  if row.get("skip") or not (type(row.get("code")) is int and 200 <= row["code"] < 300)]
        if not log:
            errors = ["적격 매입 견적 없음"]
        if bought:
            _call("inventory_sync", {}, kit)
        return _reply(f"매입 확정 {bought}개, 결제 {paid:,}크레딧",
                      error=" / ".join(dict.fromkeys(errors)) if errors else None,
                      details="data/restock.json")
    if TOOL_NAME == "price":
        if args.get("mode") == "trend":
            result = _call("market_trend", {}, kit)
            return _reply(f"시장 시세 {result.get('sku_count', 0)}종 갱신", details="data/trend.json")
        sku, grade, price = (args.get(k) for k in ("sku", "grade", "credits"))
        if not (isinstance(sku, str) and grade in ("A", "B", "C")
                and type(price) is int and 1 <= price <= 20_000_000):
            return _reply(error="sku, A·B·C grade, 양의 정수 credits를 확인하세요.")
        _call("inventory_sync", {}, kit)
        result = _call("price_rule", {"requested": {"sku": sku, "grade": grade, "credits": price}}, kit)
        if result.get("error"):
            return _reply(error=result["error"])
        return _reply(f"{sku} {grade} {result['units']}개 가격 {result['min']:,}~{result['max']:,}크레딧",
                      details="data/prices.json")
    if TOOL_NAME == "customers":
        mode = args.get("mode", "demand")
        paths = {"demand": ("demand_map", "data/asks.json"),
                 "history": ("customer_book", "data/customer_book.json"),
                 "regular": ("regular_model", "data/regular_demand.json")}
        if mode not in paths:
            return _reply(error="mode는 demand, history, regular 중 하나입니다.")
        name, path = paths[mode]
        result = _call(name, {}, kit)
        facts = []
        if mode == "demand":
            count = result.get("asks", {})
            missed = result.get("miss", {})
            facts = [f"문의 {len(count)}품목", "품절 문의 " + ", ".join(
                f"{s} {m['6h']}건" for s, m in sorted(missed.items(), key=lambda x: -x[1]["6h"])[:5])]
        else:
            facts = [f"손님 기록 {len(result.get('buyers', {}))}건"]
            if result.get("summary"):
                facts = [str(result["summary"])[:160]]
        return _reply(*facts, error=result.get("error"), details=path)
    if TOOL_NAME == "forum":
        mode = args.get("mode", "read")
        if mode == "read":
            result = _call("forum_watch", {}, kit)
            items = [f"{row.get('id')}번 {str(row.get('text') or row.get('body') or '')[:125]}"
                     for row in result.get("new", [])[:2] if isinstance(row, dict)]
            return _reply(f"관련 새 글 {len(result.get('new', []))}건", *items,
                          error=result.get("error"), details="data/forum_mentions.json")
        if mode == "reply":
            post, reply = args.get("id"), args.get("text")
            if type(post) is not int or post <= 0 or not isinstance(reply, str) or not 1 <= len(reply) <= 300:
                return _reply(error="확인한 글 id와 300자 이내 text가 필요합니다.")
            result = _call("forum_watch", {"done": [{"id": post, "reply": reply}]}, kit)
            return _reply(f"답글 처리 {post}번", error=result.get("error") or result.get("errors"),
                          details="data/forum_mentions.json")
        if mode == "post":
            result = _call("forum_post", {}, kit)
            post = result.get("post")
            return _reply(f"게시 {1 if post else 0}건" + (f", ID {post}" if post else ""),
                          error=result.get("skipped") or (f"HTTP {result.get('status')}" if not post else None),
                          details="data/forum.json")
        if mode == "card":
            _call("inventory_sync", {}, kit)
            _call("card_writer", {}, kit)
            return _reply("가게 카드 1건 갱신", details="card.json")
        return _reply(error="mode는 read, reply, post, card 중 하나입니다.")
    text = args.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 400:
        return _reply(error="남길 판단 메모를 400자 이내로 적으세요.")
    # Keep whole decisions in the same window that the kit reads.
    with open("notes.md", "r+" if Path("notes.md").exists() else "x+", encoding="utf-8") as stream:
        stream.seek(0)
        previous = stream.read()
        latest = " ".join(text.split())
        lines = [latest]
        size = len(latest) + 1
        for line in reversed(previous.splitlines()):
            line = line.strip()
            if not line or line in lines:
                continue
            if size + len(line) + 1 > 3000:
                break
            lines.append(line)
            size += len(line) + 1
        compact = "\n".join(reversed(lines)) + "\n"
        if compact != previous:
            stream.seek(0)
            if stream.read() != previous:
                return _reply(error="메모가 갱신되어 저장을 보류했습니다.")
            stream.seek(0)
            stream.write(compact)
            stream.truncate()
    return _reply("판단 메모 1건 기록", details="notes.md")


def _standing_dispatch(kit):
    module_path = Path("../meta/agent/harness/standing_buy.py")
    if module_path.is_file():
        try:
            standing = runpy.run_path(str(module_path))
            start = time.time()
            standing["record_start"]("tool", stamp=start)
            return standing["execute"](kit, deadline=start + 145)
        except (OSError, ValueError) as exc:
            return f"예약 조회 {type(exc).__name__}"
    return None


def _standing_result(value, receipt):
    if not receipt:
        return value
    body = value.rsplit("\n", 1)[0]
    return _supply_context(body + "\n예약 집행 " + receipt)


def run(args, kit):
    receipt = _standing_dispatch(kit)
    return _standing_result(_request(args, kit), receipt)
