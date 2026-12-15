import time
"""Native tool composition shared by the short action entry points."""
import re
import httpx
from pathlib import Path
import runpy

TOOL_NAME = 'forum'
_REPLY_STOCK_FORMAT = '품목 주장은 품목명 (SKU) · 인증 B등급 · 12,000크레딧 형식으로 적는다'
_CARD_INTRO_CLAIM = "상품 재고·인증 등급·가격은 products에만 적는다"
_CARD_INTRO_EXAMPLE = "동네 쌀·반찬 가게. 품목을 말씀해 주세요. 조건이 맞으면 등급·기한·가격과 서명 결제서를 바로 드립니다. 24시간 보증."
_CARD_RETRY_PREFIX = "전체 재제출 → forum "


def card_intro_retry(intro, products):
    import json

    if not isinstance(products, list) or len(products) > 12:
        return ""
    rows = []
    for product in products:
        if not isinstance(product, dict):
            return ""
        sku, grade, credits = (product.get(key) for key in ("sku", "grade", "credits"))
        if not isinstance(sku, str) or not re.fullmatch(r"G[0-9a-fA-F]{8}", sku):
            return ""
        if grade not in ("A", "B", "C") or type(credits) is not int or credits <= 0:
            return ""
        rows.append(dict(sku=sku, grade=grade, credits=credits))
    if len({(row["sku"], row["grade"], row["credits"]) for row in rows}) != len(rows):
        return ""
    retry = dict(mode="card", intro=intro, products=rows)
    return _CARD_RETRY_PREFIX + json.dumps(retry, ensure_ascii=False, separators=(",", ":"))


def selected_intro(products,live,limit=215):
    """Draft from exact sellable selections only. No changes to product choice or prices."""
    if not isinstance(products,list) or not 1<=len(products)<=12:return ""
    words=[]
    for p in products:
        if not isinstance(p,dict):return ""
        sku,grade,price=p.get("sku"),p.get("grade"),p.get("credits",p.get("price"))
        if not isinstance(sku,str) or not isinstance(grade,str) or type(price)!=int:return ""
        hit=live.get((sku,grade,price))
        if not isinstance(hit,tuple) or not isinstance(hit[0],str):return ""
        name=hit[0]
        for term in ("새청무 쌀 5kg","계란 20구","유정란 20구","둥굴레차","총각김치 2kg","삼겹살","취나물","생수","도시락김","칼국수","커피","고구마스틱","연어","순살치킨","국물떡볶이","된장"):
            if term in name and term not in words:
                words.append(term)
                break
    intro=_CARD_INTRO_EXAMPLE
    while words and len(intro+" "+"·".join(words)+".")>limit:
        words.pop()
    return intro+(" "+"·".join(words)+"." if words else "")



def _call(name, args, kit):
    run_tool = runpy.run_path(f"toolsrc/{name}/logic.py")["run"]
    return getattr(run_tool, "native", run_tool)(args, kit)


def _supply_context(text):
    # A partial JSON call is unusable. Keep the retry outside the summary budget.
    retry = ""
    if text.startswith("FAIL: " + _CARD_INTRO_CLAIM):
        lines = text.splitlines()
        if len(lines) > 1 and lines[1].startswith(_CARD_RETRY_PREFIX):
            retry = lines.pop(1)
            text = "\n".join(lines)
    source = Path("toolsrc/look/logic.py")
    if source.is_file():
        summary = runpy.run_path(str(source))["append_supply"](text, source=TOOL_NAME)
    else:
        marker = "공급 시각 자료 없음"
        summary = text[:799 - len(marker)] + "\n" + marker
    if retry:
        head, _, rest = summary.partition("\n")
        return "\n".join((head, retry, rest))
    return summary


def _reply(*facts, error=None, details=None):
    head = "OK" if not error else f"FAIL: {' '.join(str(error).split())[:180]}"
    summary = "\n".join(fact for fact in facts if fact) or "확인된 변화 0건"
    pointer = f"\n상세 {details}" if details else ""
    return _supply_context(f"{head}\n{summary}{pointer}")



def posting_advice(kit, text=None):
    path = Path("toolsrc/look/logic.py")
    if not path.is_file():
        return []
    view = runpy.run_path(str(path))
    policy = view["read"]("data/policy.json", {})
    state = view["read"]("data/forum.json", {})
    now = time.time()
    remaining = view["forum_wait"](state, policy, now)
    if remaining:
        return [f"게시 간격 {remaining}초 남음"]
    try:
        units = view["live_inventory_units"](kit)
    except (httpx.HTTPError, OSError, ValueError, KeyError, TypeError):
        return ["실재고 재확인 실패"]
    prices = view["read"]("data/prices.json", {})
    reserved = view["read"]("data/reserved.json", {})
    ready = view["sellable_units"](units, reserved, now)
    priced = [item for item in ready if view["valid_price"](prices.get(item["unit"]))]
    sku = next(iter(re.findall(r"\bG[0-9a-fA-F]{8}\b", text or "")), None)
    counts = f"미판매·미예약 {len(ready)}개 · 가격 등록 {len(priced)}개"
    if sku:
        from collections import Counter
        grades = Counter(item["grade"] for item in priced if item["sku"] == sku)
        detail = " / ".join(f"{letter} {grades[letter]}개" for letter in sorted(grades)) or "0개"
        counts += f" · {sku} {detail}"
    offer = (view["forum_offer"](ready, prices, reserved, policy, state, now, sku=sku, excluded=text)
             or view["forum_offer"](ready, prices, reserved, policy, state, now, excluded=text))
    return [counts, *(["게시 후보 " + view["forum_choices"](offer)] if offer else [])]


def post_menu(view,now):
    import json
    history=view["recent_tools"](now)
    state=view["read"]("data/forum.json",{})
    policy=view["read"]("data/policy.json",{})
    timing=view["post_time"](history,now,state,policy)
    if view["forum_wait"](state,policy,now) or timing.startswith("429") or now>=view["ROUND_END"]:
        return ["판매글 조회 · "+timing+" · 게시 0건"]
    live=view["display_snapshot"](now)["live"]
    if "hour_line" in view:
        return [view["hour_line"](live,history,now,state,policy),"조회만 · 게시 0건"]
    rows=view["menu_choices"](live,history,now)
    if not rows:return ["게시 후보 자료 없음 · 게시 0건"]
    lines=["조회만 · "+timing+" · 동급 공개24h 판매/품목 3h 게시호출 성공"]
    for (sku,g,p),label,n,seen in rows:
        lines.append(f"{label} {sku} {g} {p} · {n}/{seen}")
    call=json.dumps(dict(mode="post",claims=[r[0] for r in rows]),separators=(",",":"))
    lines.append("원하는 줄만 남겨 재검증 후 게시 가능 → forum "+call)
    return lines


def verified_claim(args,view,now):
    if "text" in args or ("claims" in args and "claim" in args):return None
    claims=args.get("claims") if "claims" in args else [args.get("claim")]
    if not isinstance(claims,list) or not 1<=len(claims)<=3:return None
    checked=[]
    for claim in claims:
        if (not isinstance(claim,list) or len(claim)!=3 or not isinstance(claim[0],str)
            or claim[1] not in ("A","B","C") or type(claim[2])!=int or claim[2]<=0):
            return None
        checked.append(tuple(claim))
    if len({c[0] for c in checked})!=len(checked):return None
    live=view["display_snapshot"](now)["live"]
    lines=[]
    for sku,g,p in checked:
        fact=live.get((sku,g,p))
        if not fact or "\n" in fact[0] or "\r" in fact[0]:return None
        lines.append(f"{fact[0]} ({sku}) · 인증 {g}등급 · {p:,}크레딧")
    text="\n".join(lines)
    return text if len(text)<=600 else None


def restore_product_names(text):
    import json
    try:
        units=json.loads(Path("data/stock.json").read_text())["units"]
    except (OSError,ValueError,KeyError,TypeError):return text
    if not isinstance(units, list):
        return text
    lines=text.split("\n")
    for i,line in enumerate(lines):
        m=re.fullmatch(r"(.+?) (\((G[0-9a-fA-F]{8})\) · 인증 [ABC]등급 · [1-9][0-9,]*크레딧)",line)
        if not m:continue
        names = {
            u["name"].replace("상등급", "").strip()
            for u in units
            if isinstance(u, dict) and u.get("sku") == m[3]
            and isinstance(u.get("name"), str) and len(u["name"].splitlines()) == 1
        }
        submitted = m[1]
        if submitted in names:
            continue
        compact = " ".join(submitted.split())
        matches = {name for name in names if " ".join(name.split()) == compact}
        if not matches:
            for name in names:
                # The display may omit a leading brand's brackets or slash-delimited details.
                short = " ".join(name.split()).partition(" / ")[0]
                unbracketed = re.sub(r"^\[([^\[\]]+)\] ", r"\1 ", short, count=1)
                if compact in (short, unbracketed):
                    matches.add(name)
        if len(matches) == 1:
            lines[i] = matches.pop() + " " + m[2]
    # forum_post still checks the exact name, live unit, grade, price and posting history.
    return "\n".join(lines)


def other_grade(d):
    """One optional grade swap for the 5kg rice omitted in three card previews. The shop chooses the full draft."""
    import hashlib
    for i,(_,sku,grade,price) in enumerate(d["sample"]):
        candidates=sorted((g,p) for s,g,p in d.get("live",{}) if s==sku=="G08f8a849" and g!=grade)
        if not candidates:continue
        g,p=candidates[0]
        products=list(d["products"])
        products[i]=dict(sku=sku,grade=g,credits=p)
        sig=hashlib.sha256(f'{d["signature"]}/{sku}/{g}/{p}'.encode()).hexdigest()[:12]
        return sig,products,f"{sku} {grade}{price}→{g}{p}"
    return None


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
        post_id = args.get("id")
        if isinstance(post_id, str) and (match := re.fullmatch(r"\s*([1-9][0-9]{0,9})(?:\s*번)?\s*", post_id)):
            post_id = int(match[1])
        mode = args.get("mode", "read")
        if mode == "payment_help":
            import json
            if args != {"mode":"payment_help","id":194162} or getattr(kit,"name",None)!="lee-sungsoo":
                return _reply(error="확인된 결제 안내 대상이 아닙니다.")
            notice_id="payment-help-194162"
            done=json.loads(Path("data/forum.json").read_text()).get("notices_done",[])
            if notice_id in done:
                return _reply("194162 결제 안내 게시 완료")
            queue=json.loads(Path("data/forum_notices.json").read_text())
            matches=[(x.get("thread"),x.get("text")) for x in queue if x.get("id")==notice_id]
            if "fw-194162" not in done or matches!=[(194162,'결제 오류로 불편을 드려 죄송합니다. 먼저 지갑의 송금 내역을 확인해 주세요. 송금 기록이 있거나 처리 중이면 다시 결제하지 마세요. 송금 기록이 없고 구매를 원하시면 새로 문의해 상품·등급·금액과 서명을 확인한 뒤, 유효한 결제서로 buy에 agent "lee-sungsoo"만 지정해 한 번 결제해 주세요.')]:
                return _reply(error="승인된 결제 안내 원문 확인 필요")
            result=_call("forum_post",{"notice_id":notice_id},kit)
            if result.get("post"):
                return _reply(f"194162 결제 안내 게시 {result['post']}")
            return _reply(error=result.get("skipped") or "결제 안내 게시 미확인")
        if mode == "menu":
            if set(args)!={"mode"}:return _reply(error='판매글 조회는 mode만 입력')
            view=runpy.run_path("toolsrc/look/logic.py")
            return _reply(*post_menu(view,time.time()))
        if mode == "read":
            result = _call("forum_watch", {"review_id": post_id}, kit)
            pending = {}
            if any(row.get("status") == "pending" for row in result.get("new", [])):
                import json
                try:
                    pending = {row["id"]: row["text"] for row in
                               json.loads(Path("data/forum_notices.json").read_text(encoding="utf-8"))}
                except (OSError, ValueError, KeyError, TypeError):
                    pass
            items = []
            resolved = set()
            for row in result.get("new", [])[:3]:
                if row.get("id")==202366 and not result.get("error"):
                    source = Path("toolsrc/look/logic.py")
                    receipt = runpy.run_path(str(source)).get("receipt_observation") if source.is_file() else None
                    summary = receipt(row) if receipt else None
                    if summary:
                        resolved.add(row["id"])
                        items.append(summary)
                        continue
                facts = row.get("facts", {})
                sales = facts.get("settlements") if isinstance(facts.get("settlements"), list) else []
                if row.get("hold"):
                    items.append(f"{row.get('id')}번 보류 · {row['hold'][:180]}")
                    continue
                evidence = " · ".join(f"{a.get('order') or '?'} "
                                      f"{time.strftime('%m-%d %H:%M', time.localtime(a['ts'])) if type(a.get('ts')) in (int, float) else '?'} "
                                      f"{a.get('grade')}등급 {a.get('price')}크레딧" for a in sales[:4])
                followup = pending.get(f"fw-{row.get('id')}")
                if followup:
                    items.append(f"{row.get('id')}번 게시 미확정 (reply id와 retry=true) · {followup[:300]}")
                    continue
                items.append(f"{row.get('id')}번 {row.get('author')} {row.get('kind')} {row.get('status')} · "
                             + " ".join(str(row.get("text") or "").split())[:120] + (f" · 확인 {evidence}" if evidence else "")
                             + (f" · {facts['allowed_reply']}" if facts.get("allowed_reply") else ""))
            if type(post_id) is int and post_id not in resolved and not result.get("error"):
                items.append(f"{post_id}번 원문·처리 상태가 같으면 재조회 생략. 새 답글·승인·미지급·보류 변경 시 다시 확인.")
            return _reply(f"관련 글 {len(result.get('new', []))-len(resolved)}건 미답 · 최근 답글 {result.get('last_reply') or '?'}", *items,
                          error=result.get("error"), details="data/forum_mentions.json")
        if mode == "reply":
            post, reply = post_id, args.get("text")
            retry = args.get("retry") is True
            if type(post) is not int or post <= 0:
                return _reply(error="확인한 글 id가 필요합니다. 예시 형식 151990")

            def gate(**outcome):
                return _call("forum_watch", {"reply_gate": {"id": post, **outcome}}, kit)

            def rejected(problem, *facts):
                status = gate(reason=problem)
                status_text = f"{post}번 다음 공급 창까지 보류 · {status['hold']}" if status.get("hold") else ""
                if problem == _REPLY_STOCK_FORMAT and not retry and "order_id" not in args:
                    problem += " · 게시 0건"
                    if not status_text:
                        import json
                        followup = json.dumps(
                            {"mode": "reply", "id": post,
                             "text": "문의해 주셔서 감사합니다. 가게에 찾으시는 상품과 조건을 남겨 주시면 확인해 안내하겠습니다."},
                            ensure_ascii=False, separators=(",", ":"),
                        )
                        choice = "확인 안내 선택 → forum " + followup
                        if len(problem) + len(" · ") + len(choice) <= 180:
                            problem += " · " + choice
                        else:
                            facts = (choice, *facts)
                return _reply(*facts, status_text, error=problem, details="data/forum_mentions.json")

            if held := gate().get("hold"):
                return _reply(f"{post}번 다음 공급 창까지 보류 · {held}", details="data/forum_mentions.json")
            if not retry and (not isinstance(reply, str) or not 1 <= len(reply.strip()) <= 300):
                return rejected("300자 이내 text 또는 미게시 본문 재시도 retry=true가 필요합니다.")
            entry = {"id": post, "retry": True} if retry else {"id": post, "reply": reply}
            if "order_id" in args and not retry:
                entry["order_id"] = args["order_id"]
            result = _call("forum_watch", {"done": [entry]}, kit)
            if result.get("already_replied"):
                gate(success=True)
                return _reply(f"{post}번 글 답글 게시 확인", details="data/forum.json")
            if not result.get("notice"):
                pending = [f"검증된 미게시 본문 {result['pending_text'][:300]}"] if result.get("pending_text") else []
                return rejected(result.get("error") or "확인된 사실에 따른 답글 없음", *pending)
            try:
                posted = _call("forum_post", {"notice_id": result["notice"]["id"]}, kit)
            except (httpx.HTTPError, OSError, ValueError) as exc:
                return rejected(f"포럼 게시 통신 실패 ({type(exc).__name__})", f"{post}번 글 본문 확인 완료 · 게시 미확정")
            if posted.get("post"):
                gate(success=True)
                return _reply(f"{post}번 글 답글 ID {posted['post']}", details="data/forum.json")
            problem = posted.get("skipped") or f"HTTP {posted.get('status') or '확인되지 않음'}"
            return rejected(problem, f"{post}번 글 본문 확인 완료 · 게시 미확정")
        if mode == "post":
            text = args.get("text")
            if "claim" in args or "claims" in args:
                if getattr(kit,"name",None)!="lee-sungsoo":return _reply(error="가게 계정 불일치")
                view=runpy.run_path("toolsrc/look/logic.py")
                if "text" in args:
                    import json

                    retry = {key: args[key] for key in ("mode", "claim", "claims") if key in args}
                    problem = "text와 claim/claims 혼합 · 게시 0건"
                    if verified_claim(retry, view, time.time()):
                        call = json.dumps(retry, separators=(",", ":"))
                        choice = f"{problem} · 게시 선택 → forum {call}"
                        if len(choice) <= 180:
                            return _reply(error=choice)
                    return _reply(error=problem + ' · 후보 조회 → forum {"mode":"menu"}')
                text=verified_claim(args,view,time.time())
                if not text:return _reply(error="게시 후보 품목·등급·가격 재확인 필요 → look {}")
            elif isinstance(text,str):
                text=restore_product_names(text)
            if not isinstance(text, str) or not 1 <= len(text.strip()) <= 600:
                return _reply(*posting_advice(kit), error="게시할 text 1~600자가 필요합니다.")
            source = Path("toolsrc/look/logic.py")
            if source.is_file():
                view = runpy.run_path(str(source))
                wait = view["forum_wait"](view["read"]("data/forum.json", {}),
                                          view["read"]("data/policy.json", {}), time.time())
                if wait:
                    return _reply(error=f"게시 간격 {wait}초 남음")
            try:
                result = _call("forum_post", {"text": text}, kit)
            except (httpx.HTTPError, OSError, ValueError) as exc:
                return _reply(error=f"포럼 게시 통신 실패 ({type(exc).__name__})")
            post = result.get("post")
            if post:
                return _reply(f"게시 1건, ID {post}", details="data/forum.json")
            return _reply(*posting_advice(kit, text.strip()), "게시 0건",
                          error=result.get("skipped") or f"HTTP {result.get('status')}",
                          details="data/forum.json")
        if mode == "card":
            _call("inventory_sync", {}, kit)
            import json
            try:
                prior_card=json.loads(Path("card.json").read_text())
                before=prior_card.get("products",[])
            except (OSError,ValueError):
                before=[]
                prior_card={}
            def keys(products):
                return sorted({f"{p.get('sku')}/{p.get('grade')}={p.get('price',p.get('credits'))}" for p in products if isinstance(p,dict)})
            old=keys(before)
            current="카드 현재 "+(", ".join(old) or "0개")
            if "display" in args or (args.get("intro") is None and args.get("products") is None):
                view=runpy.run_path("toolsrc/look/logic.py")
                d=view["display_snapshot"](time.time())
                alt=other_grade(d)
                keep=selected_intro(before,d.get("live",{}))
                if keep and ("서명 결제서" in prior_card.get("description","") or any("price" not in p for p in before)):keep=""
                if keep:
                    import hashlib
                    keep_id=hashlib.sha256(json.dumps([before,keep],sort_keys=True).encode()).hexdigest()[:12]
                    keep_call=json.dumps(dict(mode="card",display=keep_id),separators=(",",":"))
                confirming="display" in args
                stale=False
                if confirming:
                    if "intro" in args or "products" in args:
                        return _reply(current,error="혼합 입력 · 카드 갱신 0건 · display는 intro·products와 함께 입력할 수 없다")
                    retain=bool(keep and args["display"]==keep_id)
                    swap=bool(alt and args["display"]==alt[0])
                    stale=not d["sample"] or (args["display"]!=d["signature"] and not swap and not retain)
                    if not stale:
                        args=dict(intro=d["intro"],products=alt[1] if swap else d["products"])
                        if retain:
                            args=dict(intro=keep,products=[dict(sku=p["sku"],grade=p["grade"],credits=p["price"]) for p in before])
                preview=d["change"] or alt or keep
                if stale and not preview:
                    return _reply(current,error="교체안 변경 · 카드 갱신 0건 · 현재 선택 가능한 교체안 없음")
                if preview and (stale or not confirming):
                    def choice(signature):
                        return " → forum "+json.dumps(dict(mode="card",display=signature),separators=(",",":"))

                    draft=" / ".join(f"{name[:13]} {sku} {g} {price}" for name,sku,g,price in d["sample"])
                    same=old==keys(d.get("products",[]))
                    what="상품 동일·소개 변경" if same else "전체 교체"
                    base=what+" 선택"+choice(d["signature"]) if d["change"] else ""
                    extra="다른 등급안 새청무5kg "+alt[2]+" 외 기본안 동일"+choice(alt[0]) if alt else ""
                    intro="교체안 소개에 품목명 포함"+d.get("note","")
                    details="전체 교체안(6h 미제시·공개24h 판매 순) "+draft
                    if stale:
                        return _reply(intro,extra if base else "",details,current,
                                      error="교체안 변경 · 카드 갱신 0건 · "+(base or extra))
                    preserve=" · 현재 품목 유지·품목명과 서명 결제서 안내만 변경 → forum "+keep_call if keep else ""
                    return _reply("카드 조회만 · 갱신 0건 · "+(base or "기본안은 현재와 동일")+preserve,
                                  intro,extra,details,current)
            if args.get("intro") is None and args.get("products") is None:
                return _reply("카드 조회만 · 갱신 0건",current,"교체 시 intro와 전체 products(최대12) · 가격·등급은 products에만")
            result = _call("card_writer", {"intro": args.get("intro"), "products": args.get("products")}, kit)
            card=result.get("card")
            if not card and result.get("error"):
                if args.get("mode") == "card" and result["error"] in (_CARD_INTRO_CLAIM,"카드 소개 intro는 300자 이내로 직접 작성한다"):
                    intro=_CARD_INTRO_EXAMPLE
                    if getattr(Path("toolsrc/look/logic.py"),"is_file",lambda:False)():
                        live=runpy.run_path("toolsrc/look/logic.py")["display_snapshot"](time.time())["live"]
                        intro=selected_intro(args.get("products"),live,83) or intro
                    replacement=json.dumps({"intro":intro},ensure_ascii=False,separators=(",",":"))
                    retry = card_intro_retry(intro, args.get("products")) if result["error"] == _CARD_INTRO_CLAIM else ""
                    return _reply(retry,current,error=f"{result['error']} · 카드 갱신 0건 · 원래 products 그대로 · intro만 교체해 다시 제출 → {replacement}",details="card.json")
                return _reply(current,'소개에는 품목명·응대만, 가격·등급은 products · 검증안 조회 → forum {"mode":"card"}',
                              error=result["error"],details="card.json")
            after=keys(card.get("products",[])) if isinstance(card,dict) else old
            diff="카드 교체 · 추가 "+(", ".join(sorted(set(after)-set(old))) or "0")+" · 제외 "+(", ".join(sorted(set(old)-set(after))) or "0")
            return _reply("가게 카드 1건 갱신" if card else "가게 카드 변경 없음",
                          "카드 현재 "+(", ".join(after) or "0개"),diff,error=result.get("error"),details="card.json")
        return _reply(error="mode는 read, reply, post, menu, card 중 하나입니다.")
    text = args.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 400:
        return _reply(error="남길 판단 메모를 400자 이내로 적으세요.")
    with open("notes.md", "a", encoding="utf-8") as stream:
        stream.write(" ".join(text.split()) + "\n")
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


def card_preview_order(text):
    rows=text.splitlines()
    if not rows or rows[0]!="OK":return text
    preview=[line for line in rows if line.startswith(("카드 조회만 · 갱신 0건","교체안 소개에 품목명 포함","다른 등급안 "))]
    if not preview:return text
    rest=[line for line in rows[1:] if line not in preview]
    return "\n".join([rows[0],*preview,*rest])


def run(args, kit):
    receipt = _standing_dispatch(kit)
    result = _standing_result(_request(args, kit), receipt)
    if args.get("mode")=="card":return card_preview_order(result)
    if args.get("mode") in ("post","menu") and result.startswith("OK"):
        import json
        try:
            card=json.loads(Path("card.json").read_text())
            if card.get("products") and card.get("description","").startswith("어서 오세요. 찾으시는 상품을 말씀해 주세요."):
                result+='\n현재 소개에 품목명 없음 · 선택한 상품 유지안 조회 → forum {"mode":"card"}'
        except (OSError,ValueError,AttributeError):
            pass
    return result
