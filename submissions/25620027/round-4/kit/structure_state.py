# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""R4 structured inquiry and state readers shared by the runner and observation."""
import fcntl
import hashlib
import json
import os
import re
from pathlib import Path

SECRET=re.compile(
    r"[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{8,}|"
    r"\b(?:sk-[A-Za-z0-9_-]{12,}|(?:0x)?[a-fA-F0-9]{64})\b|"
    r"(?i:(?:claim[ _-]?code|private[ _-]?key|API[ _-]?key|토큰|비밀키)\s*[=:]\s*\S+)")
LEGACY_KEY=re.compile(r"(?i)(?:키|claim code|접속코드|api[_ ]?key)\s*[:=]\s*[^\s,]+")
SKU=re.compile(r"(?<![A-Za-z0-9_])G[0-9a-f]{8}(?![A-Za-z0-9_])",re.I)
REASONS={"stockout","conditions","reserved","deadend"}

def read(path,default=None):
    try:return json.loads(path.read_bytes())
    except (OSError,ValueError):return default

def write(path,value):
    temp=path.with_name(f".{path.name}.{os.getpid()}.new")
    with temp.open("w",encoding="utf-8") as f:
        json.dump(value,f,ensure_ascii=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    temp.replace(path)

def recent_jsonl(path,limit=4_000_000):
    try:
        with path.open("rb") as file:
            start=max(0,file.seek(0,os.SEEK_END)-limit)
            file.seek(start)
            if start:file.readline()
            for line in file:
                try:
                    row=json.loads(line)
                    if isinstance(row,dict):yield row
                except (UnicodeError,ValueError):continue
    except OSError:return

def canonical_inquiries(path):
    latest={}
    for r in recent_jsonl(path):
        ident=r.get("id") or str((r.get("task"),r.get("ts"),r.get("text")))
        if ident not in latest or r.get("structure_version",0)>=latest[ident].get("structure_version",0):
            latest[ident]=r
    return sorted(latest.values(),key=lambda r:r.get("ts",0))

def safe(text,limit):
    return SECRET.sub("[가림]",LEGACY_KEY.sub("[가림]",str(text or "")))[:limit]

def inquiry_result(args,response,scope,now):
    text=str(args.get("text") or "")[:1500]
    task=str(args.get("task_id") or "")[:80]
    history=args.get("history") or []
    data=response.get("data") if isinstance(response.get("data"),dict) else {}
    tickets=data.get("checkout_jwts") or []
    quoted={x["sku"] for x in tickets if isinstance(x,dict) and x.get("sku")}
    quoted.update(x for x in data.get("priced_skus",[]) if isinstance(x,str))
    quoted.update(x for x in data.get("quoted_skus",[]) if isinstance(x,str))
    if data.get("inventory_preview") and not quoted:
        quoted.update(SKU.findall(str(response.get("reply") or "")))
    requested=scope.get("scope_skus") or []
    fixed={x.casefold() for x in scope.get("named_skus",[])}
    explicitly_asked={m[0].casefold() for m in SKU.finditer(text)}
    reasons=[]
    checks=data.get("inventory_checks") or [data.get("inventory_check")]
    for check in checks:
        if isinstance(check,dict) and check.get("reason") in REASONS:
            reasons.append({k:check[k] for k in ("sku","reason") if k in check})
    groups=scope.get("groups") or {}
    if scope.get("authenticated") is True:
        for group,skus in groups.items():
            if not skus:reasons.append({"label":group,"reason":"stockout"})
        for sku in sorted(explicitly_asked-fixed):
            reasons.append({"sku":sku,"reason":"stockout"})
    if response.get("defer") or response.get("route"):
        status="model_requested"
    elif quoted:
        status="quoted"
    elif reasons:
        status="unavailable"
    elif requested or explicitly_asked or groups:
        status="deadend"
        reasons.append({"reason":"deadend"})
    else:
        status="replied"
    return {
        "id":hashlib.sha256(json.dumps([task,len(history),safe(text,1500)],ensure_ascii=False).encode()).hexdigest(),
        "ts":int(now),"task":task,"customer":safe(args.get("claimed_from"),80),
        "structure_version":2,"text":safe(text,1500),"reply":safe(response.get("reply"),600),
        "quoted_skus":sorted(quoted),"scope_skus":requested,"named_skus":scope.get("named_skus",[]),"skus":sorted(explicitly_asked),
        "rule_items":[{"label":label} for label in groups],
        "reason":reasons[0]["reason"] if reasons else None,"reasons":reasons,"status":status,
        "checkout_count":len(tickets),
    }

def record_inquiry(root,args,response,scope,now):
    path=root/"state/customer-inquiries.jsonl"
    row=inquiry_result(args,response,scope,now)
    with (path.parent/"customer-inquiries.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        with path.open("a",encoding="utf-8") as f:
            f.write(json.dumps(row,ensure_ascii=False)+"\n")
    return row

def valid_prices(value):
    rows=[value] if isinstance(value,dict) else value
    if not isinstance(rows,list):
        return False
    return all(isinstance(x,dict) and SKU.fullmatch(str(x.get("sku") or ""))
               and x.get("grade") in ("A","B","C")
               and type(x.get("price")) is int and x["price"]>0
               and ("approved_below_cost" not in x or type(x["approved_below_cost"]) is bool) for x in rows)

def maintain_prices(root,now):
    state=root/"state"
    path=state/"owner-prices.json"
    last=state/"owner-prices-last-good.json"
    with (state/"owner-prices-maintenance.lock").open("a") as handle:
        fcntl.flock(handle,fcntl.LOCK_EX)
        old=read(last,{})
        if not path.is_file():return
        stat=path.stat()
        raw=read(path)
        if not valid_prices(raw):
            good=old.get("rows")
            has_last=valid_prices(good)
            # Check that a concurrent owner edit did not replace this file before repair.
            current=path.stat()
            if (current.st_ino,current.st_mtime_ns)!=(stat.st_ino,stat.st_mtime_ns):return
            if has_last:write(path,good)
            if old.get("invalid_mtime_ns")!=stat.st_mtime_ns:
                with (root/"logs/owner-prices-audit.jsonl").open("a") as f:
                    f.write(json.dumps({"ts":int(now),"kind":"invalid_file","fallback_available":has_last})+"\n")
                if not has_last:write(last,{**old,"invalid_mtime_ns":stat.st_mtime_ns})
            return
        if stat.st_mtime_ns==old.get("mtime_ns") and stat.st_ino==old.get("inode"):return
        rows=[raw] if isinstance(raw,dict) else raw
        previous={(x.get("sku"),x.get("grade"),x.get("price")) for x in old.get("rows",[]) if x.get("approved_below_cost") is True}
        changes=[x for x in rows if x.get("approved_below_cost") is True
                 and (x["sku"],x["grade"],x["price"]) not in previous]
        if changes:
            with (root/"logs/owner-prices-audit.jsonl").open("a",encoding="utf-8") as f:
                for x in changes:
                    f.write(json.dumps({"ts":int(now),"kind":"approved_below_cost",
                                        "written_at":stat.st_mtime,"stored_as_uid":stat.st_uid,
                                        "declared_actor":safe(x.get("written_by"),80) or None,
                                        "sku":x["sku"],"grade":x["grade"],"price":x["price"]})+"\n")
        write(last,{"mtime_ns":stat.st_mtime_ns,"inode":stat.st_ino,"rows":rows})

def fresh_stock(root,now,limit=1800):
    path=root/"state/stock.json"
    value=read(path)
    if not isinstance(value,dict):return None
    stamp=value.get("observed_at")
    if type(stamp) not in (int,float):
        stamp=path.stat().st_mtime if path.exists() else 0
    return value if -5<=now-stamp<=limit else None

# Reference thresholds from the structure review, section 6.
# 1: 5 inquiries, 0 quotes, and 3 ledger units in 30 minutes.
# 2: at least 3 eligible supply SKUs and 0 purchases.
# 3: restart count increases or the process restarts within 120 seconds of start.
# 4: the WORLD request model differs from the configured model.
# 5: prices and competitor prices 25m, stock 30m, sold index 60m, trade cursor 10m.
# 6: 3 signature/payment rejection messages in 10 minutes.
# 7: at least one unsettled, unrefunded inbound payment older than 5 minutes.
# 8: 10-minute quote rate after approval below half the preceding hour's rate.
# 9: follow-ups within 30 seconds in more than 25% of inquiries over 30 minutes.
# 10: 0 A/B units and at least 3 units in public stock for a SKU.
# 11: at least one unclassified settlement following a shop URL change.
# 12: a named inquiry for a stocked product with a list price over 50,000.
# 13: multi-checkout answers and at least one answer containing an already-settled unit.

FAILURE=re.compile(r"(?:서명|결제|checkout).{0,28}(?:거절|실패|불일치|되지\s*않|불가)|not signed",re.I)

def age(path,now):
    try:return max(0,int(now-path.stat().st_mtime))
    except OSError:return None

def quote_rate(rows):
    n=len(rows)
    q=sum(bool(x.get("quoted_skus")) for x in rows)
    return {"quotes":q,"inquiries":n,"rate":round(q/n,4) if n else None}

def inquiry_window(rows,blocks,start,end):
    from collections import Counter
    sample=[row for row in rows if start<=row.get("ts",0)<end]
    states=Counter()
    for row in sample:
        status=row.get("status")
        if status=="unavailable" or status=="missing":
            status=row.get("reason") or status
        states[status]+=1
    fields=("quoted","deadend","conditions","reserved","stockout")
    numbers={state:states.pop(state,0) for state in fields}
    grades=Counter(row["reason"] for row in blocks if row.get("reason") and start<=row.get("ts",0)<end)
    return {"status":numbers,"other":sum(states.values()),"inquiries":len(sample),
            "checkout_issued":sum(row.get("checkout_count",0) or 0 for row in sample),
            "checkout_blocks":dict(grades)}


def measure(root,now,stock_rows,container,model):
    from collections import Counter
    state=root/"state"
    blocks=list(recent_jsonl(state/"checkout-blocks.jsonl"))
    blocks.extend(recent_jsonl(root/"logs/checkout-blocks.jsonl"))
    blocks.extend({"ts":row["ts"],"reason":row["result"]}
                  for row in recent_jsonl(state/"checkout-delivery-audit.jsonl")
                  if type(row.get("ts")) in (int,float) and row.get("result") not in (None,"ok"))
    observations=canonical_inquiries(state/"customer-inquiries.jsonl")
    recent=[r for r in observations if now-1800<=r.get("ts",0)<=now]
    inquiries=Counter()
    quotes=Counter()
    repeats=0;latest={}
    for row in recent:
        sku_set=set(row.get("skus") or row.get("named_skus") or row.get("scope_skus") or ())
        inquiries.update(x[0].upper()+x[1:].lower() for x in sku_set if SKU.fullmatch(str(x)))
        quotes.update(set(row.get("quoted_skus",[])))
        customer=row.get("customer") or row.get("task")
        if customer:
            ts=row["ts"]
            repeats+=int(customer in latest and 0<=ts-latest[customer]<=30)
            latest[customer]=ts
    stock=fresh_stock(root,now)
    authenticated=stock and stock.get("source")=="authenticated_inventory"
    by_grade=stock.get("units_by_sku",{}) if authenticated else {}
    ledger=stock_rows if isinstance(stock_rows,dict) else {}
    skus=sorted(set(ledger)|inquiries.keys()|quotes.keys()|set(by_grade))
    items={
        k:{"inquiries_30m":inquiries[k],"quotes_30m":quotes[k],
           "ledger_stock":ledger.get(k,0) if stock_rows is not None else None,
           "ab_stock":sum(u.get("grade") in ("A","B") and (u.get("expires_at") or now+1)>now
                         for u in by_grade.get(k,[])) if authenticated else None}
        for k in skus
    }
    windows=read(state/"restock-windows.json",{})
    recent_window=max((v for v in windows.values() if isinstance(v,dict)),
                      key=lambda v:v.get("slot",0),default={})
    supply={k:recent_window.get(k) for k in ("slot","eligible","bought","spent","cap","purchase_brake")}
    forge=list(recent_jsonl(root/"logs/forge.jsonl"))
    approval=max((r for r in forge if r.get("passed") is True and type(r.get("ts")) is int),
                 key=lambda r:r["ts"],default={})
    change=None
    alerts=[]
    if approval:
        mark=approval["ts"]
        change={"tool":approval.get("tool"),"version":approval.get("version"),"at":mark,
                "after_10m":quote_rate([r for r in observations if mark<=r["ts"]<min(now,mark+600)]),
                "before_1h":quote_rate([r for r in observations if mark-3600<=r["ts"]<mark]),
                "window_complete":now>=mark+600}
        evidence=inquiry_window(observations,blocks,mark,min(now,mark+600))
        if evidence["inquiries"]:
            rate=evidence["status"]["deadend"]/evidence["inquiries"]
            change["deadend_rate"]=round(rate,4)
            if rate>0.30:
                alerts.append({"kind":"deadend_rate_after_approval","tool":approval.get("tool"),
                               "version":approval.get("version"),"deadend_rate":round(rate,4),
                               "sample":evidence["inquiries"],"window_complete":change["window_complete"]})
    sync=max((r.get("ts",0) for r in recent_jsonl(root/"logs/react.jsonl")
              if r.get("action")=="trade_book" and (r.get("args") or {}).get("op")=="sync"
              and ("'ok': True" in str(r.get("observation")) or '"ok": true' in str(r.get("observation")))),
             default=0)
    refunds=read(state/"refund-watch.json",{})
    observed_refunds=refunds.get("scanned_at",0)
    problems=read(state/"forum-hour-rank.json",{})
    return {"alerts":alerts,"generated_at":int(now),
            "inquiries_10m":inquiry_window(observations,blocks,now-600,now),
            "inquiries_30m":inquiry_window(observations,blocks,now-1800,now),
            "sku":items,"latest_supply_window":supply,
            "container":container,"world_model":model,
            "age_seconds":{**{key:age(state/(key+".json"),now)
                             for key in ("prices","competitor-prices","stock","market-sold-skus")},
                           "trade_cursor":int(now-sync) if sync else None},
            "signature_or_payment_rejections_10m":sum(bool(FAILURE.search(r.get("text") or ""))
                                                       for r in recent if r["ts"]>=now-600),
            "unsettled_inbound_older_than_5m":sum(1 for r in refunds.get("candidates",{}).values()
                                                if r.get("ts",now)<=now-300) if 0<=now-observed_refunds<=180 else None,
            "inbound_scan_age_seconds":int(now-observed_refunds) if observed_refunds else None,
            "latest_approval":change,"repeat_30s":{"count":repeats,"inquiries":len(recent),
                            "rate":round(repeats/len(recent),4) if recent else None},
            "multi_checkout_replies_30m":sum(r.get("checkout_count",0)>=2 for r in recent),
            "unclassified_settlements_last_hour":problems.get("unresolved_settles")}


from math import isfinite as _p1_isfinite


p1_SKU_CODE = re.compile(r"(?<![A-Za-z0-9_])(?:G|S)[0-9a-f]{8}(?![A-Za-z0-9_])", re.I)
p1_GRADE_LINE = re.compile(r"\b[ABC]\s*등급\b", re.I)
p1_SALE_LINE = re.compile(r"\b[ABC]\s*등급.{0,80}(?:\d[\d,]*\s*(?:원|credits|크레딧)|보증\s*\d)", re.I)
p1_NO_CHECKOUT = re.compile(r"결제\s*가능\s*단위.{0,12}(?:없|않)|결제할\s*수\s*있는\s*단위.{0,10}없")
p1_INTERNAL = re.compile(
    r"checkout_jwt[s]?|stockout|grade_price_order|scope_skus|checkout_scope_or_stock_blocked",
    re.I,
)
p1_OLDER_CHECKOUT = re.compile(r"지난\s*결제서|새\s*결제서.{0,12}보내드렸|죄송")
p1_FILLER = re.compile(r"결제서는\s*\d+분간|buy에서|보증(?:은|\s)")
p1_ADDONS = re.compile(r"곁들|묶음으로|함께\s*추천|함께\s*권|추가로\s*(?:권|추천)")
p1_EXPIRING = re.compile(r"임박|떨이|마감\s*특가")
p1_NO_EXPIRING = re.compile(r"(?:임박|떨이|마감\s*특가)[^.!?]{0,20}(?:빼|제외|말고|안\s*사|사지\s*않)")
p1_RETRY_APOLOGY = "지난 결제서로 불편을 드려 죄송해요. 현재 재고로 다시 확인했습니다."
p1_WAITING = "지금은 다른 손님 결제 대기 중입니다."


def p1_accepts_life(row, text, now):
    if row.get("kind") != "food":
        return True
    deadline = row.get("expires_at")
    if type(deadline) not in (int, float) or not _p1_isfinite(deadline) or deadline <= now + 1800:
        return False
    return (row.get("grade") != "C" or deadline >= now + 10800
            or bool(p1_EXPIRING.search(text) and not p1_NO_EXPIRING.search(text)))


def p1_clean_label(value, explicit):
    value = str(value or "").replace("\n", " ").strip()
    value = p1_SKU_CODE.sub(lambda m: m[0] if m[0].casefold() in explicit else "", value)
    return re.sub(r"\s*\(\s*\)", "", value).strip()


def p1_clean_offer_lines(reply, offered_skus, approved_skus, requested_text):
    """Keep genuine unfilled-item notices and remove superseded draft quote lines."""
    explicit = {m[0].casefold() for m in p1_SKU_CODE.finditer(requested_text)}
    offered_codes = {sku.casefold() for sku in offered_skus}
    accepted_codes = {sku.casefold() for sku in approved_skus}
    kept = []
    for line in reply.splitlines():
        referenced = {m[0].casefold() for m in p1_SKU_CODE.finditer(line)}
        if p1_SALE_LINE.search(line) or p1_OLDER_CHECKOUT.search(line) or p1_FILLER.search(line):
            continue
        if p1_INTERNAL.search(line) or p1_ADDONS.search(line):
            continue
        if referenced & offered_codes and referenced <= offered_codes:
            if p1_GRADE_LINE.search(line) or (referenced & accepted_codes) or p1_NO_CHECKOUT.search(line):
                continue
        if p1_NO_CHECKOUT.search(line) and (not referenced or referenced & accepted_codes):
            continue
        cleaned = p1_clean_label(line, explicit)
        if cleaned:
            kept.append(cleaned)
    return kept


def p1_expiry_text(expires_at, now):
    minutes = int((expires_at - now) // 60)
    hours, remaining = divmod(minutes, 60)
    if not hours:
        return f"{remaining}분"
    return f"{hours}시간 {remaining}분" if remaining else f"{hours}시간"


def p1_warranty_text(warranty):
    return f"{warranty:g}시간" if warranty else "없음"


def p1_compose(kept, metadata, draft, requested_text, now, recovered):
    """Build the displayed rows in exactly the same order as the signed artifacts."""
    explicit = {m[0].casefold() for m in p1_SKU_CODE.finditer(requested_text)}
    # SUNGJINHO: Preserve a receipt-verified 130 notice before any checkout item.
    paid_notice = re.compile(
        r"확인했습니다\. [\d,]+ credits를 \d{2}/\d{2} \d{2}:\d{2}:\d{2} KST에 돌려드렸습니다\. "
        r"송금 기록: https://explorer-testnet\.maroo\.io/tx/0x[a-f0-9]{64}"
        r"(?: \(문의하신 금액 [\d,]+ credits\))?\Z")
    first = next((line for line in draft if paid_notice.fullmatch(line)), None)
    lines = [first] if first else []
    draft = [line for line in draft if line != first] if first else draft
    warranties = []
    for pos, (offer, _token) in enumerate(kept, 1):
        fact = metadata[offer["digest"]]
        product = p1_clean_label(fact["name"], explicit) or "요청하신 상품"
        if offer["sku"].casefold() in explicit and offer["sku"].casefold() not in product.casefold():
            product += f" ({offer['sku']})"
        life = " · 남은 기한 " + p1_expiry_text(fact["expires_at"], now) if fact.get("kind") == "food" else ""
        lines.append(f"{product} · {offer['grade']}등급 · {offer['price']:,} credits{life}")
        value = offer.get("warranty_hours")
        if type(value) in (int, float) and _p1_isfinite(value) and value >= 0:
            warranties.append((pos, value))
    lines.extend(draft)
    if recovered:
        lines.append(p1_RETRY_APOLOGY)
    if len(kept) == 1:
        lines.append("결제서는 10분간 유효합니다. buy에서 agent 이름만 지정하면 이 결제서가 선택됩니다.")
    else:
        lines.append("결제서는 10분간 유효합니다. buy에서 agent 이름만 지정하면 첫 번째 결제서가 선택됩니다.")
    if warranties and len(warranties) == len(kept) and all(value == warranties[0][1] for _, value in warranties):
        lines.append(f"보증 {p1_warranty_text(warranties[0][1])}")
    elif warranties:
        details = " · ".join(f"{pos}번 {p1_warranty_text(value)}" for pos, value in warranties)
        lines.append(f"보증 {details}")
    return "\n".join(lines)
