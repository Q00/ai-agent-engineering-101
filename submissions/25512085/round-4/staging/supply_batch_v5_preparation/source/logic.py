import csv, json, math, msvcrt, os, re, time, unicodedata



def pack_limits(policy):
    defaults={"egg_max_count":20,"multipack_max_units":12,"food_max_kg":2.0}
    values=policy.get("pack_limits",{})
    if not isinstance(values,dict):
        raise ValueError("invalid pack_limits")
    for key,default in defaults.items():
        value=values.get(key,default)
        if (type(value) not in ((int,float) if key=="food_max_kg" else (int,))
                or not 0<value<=10000 or not math.isfinite(value)):
            raise ValueError("invalid pack limit: "+key)
        defaults[key]=value
    return defaults


def pack_profile(name,kind,category=""):
    text=unicodedata.normalize("NFKC",str(name or "")).lower()
    text=re.sub(r"(?<=\d),(?=\d{3}\b)","",text)
    number=r"(?<![\d.,])([1-9]\d{0,5})"
    units=r"(?:개입|구|개|팩|봉지|봉|입|병|캔|통|모|세트)"
    suffix=r"(?=$|[^가-힣a-z]|짜리|으로|만|씩|은|는|를|이|포장)"
    count_re=number+r"\s*"+units+suffix
    mass_re=r"(?<![\d.,])(\d{1,6}(?:\.\d{1,4})?)\s*(kg|ml|g|l)(?![a-z])"
    x_re=r"\s*[x×*]\s*([1-9]\d{0,5})"
    egg=kind=="food" and ("계란" in category.rsplit(">",1)[-1] and
        category.rsplit(">",1)[-1]!="계란/유제품" or
        re.search(r"계란|달걀|유정란",text) and not re.search(r"과자|케이크|계란말이|크기",text)
        or re.search(number+r"\s*구"+suffix,text))
    pieces=[int(x) for x in re.findall(count_re,text)]
    pieces+= [int(x) for x in re.findall(x_re+r"(?=$|\s|[)\],+]|"+units+r")",text)]
    nested=[int(n)*int(mult) for n,mult in re.findall(count_re+x_re,text)]
    masses=[]
    volumes=[]
    for match in re.finditer(mass_re,text):
        n,u=match.groups()
        rest=text[match.end():]
        adjacent=re.match(x_re+r"|[\s()]*"+count_re,rest)
        mult=int(next(x for x in adjacent.groups() if x)) if adjacent else 1
        values=volumes if u in ("ml","l") else masses
        values.append((float(n)*(1 if u in ("kg","l") else .001),mult))
    egg_counts=[int(x) for x in re.findall(number+r"\s*구"+suffix,text)]
    return {"eggs":max((egg_counts or pieces)+nested,default=0) if egg else 0,
            "units":max(pieces+nested,default=0) if not egg else 0,
            "kg":round(sum(m*mult for m,mult in masses) if "+" in text else
                       max((m*mult for m,mult in masses),default=0),6) if kind=="food" else 0,
            "parsed":bool(pieces or masses or volumes)}


def pack_violations(profile,limits):
    return [key for key,field in (("egg_max_count","eggs"),("multipack_max_units","units"),("food_max_kg","kg"))
            if profile[field]>limits[key]]


def pack_gate(name,kind,category,policy,owner=False):
    limits=pack_limits(policy)
    profile=pack_profile(name,kind,category)
    over=pack_violations(profile,limits)
    if over:
        msg="대용량 사입 금지 — 소포장 우선"
        return {"blocked":not owner,"over":over,"warning":msg+" (사장 지정·결재 예외)" if owner else msg}
    if not profile["parsed"]:
        return {"blocked":False,"over":[],"warning":"포장 규격 파싱 불가 — 확인 필요"}
    return {"blocked":False,"over":[],"warning":None}

def _min_food_hours(value):
    try:
        hours = float(value)
    except (TypeError, ValueError, OverflowError):
        return 24.0
    return max(24.0, hours) if math.isfinite(hours) else 24.0


def _inspect_quote_units(q, now_ts, *, cat_kind=None, min_food_hours=24.0, expected_qty=None, owner_min_hours=None):
    """Do not authorize payment if the 402 quote lacks verifiable unit quality."""
    if not isinstance(q, dict):
        return False, [{"reason": "units_missing"}]
    units = q.get("units")
    if units is None and isinstance(q.get("quote"), dict):
        units = q["quote"].get("units")
    if not isinstance(units, list) or not units:
        return False, [{"reason": "units_missing"}]
    if expected_qty is not None and len(units) != expected_qty:
        return False, [{"reason": "units_qty_mismatch", "expected_qty": expected_qty, "quoted_qty": len(units)}]

    cat_kind = str(cat_kind or "").strip().lower()
    limit = _min_food_hours(min_food_hours)
    if type(owner_min_hours) is int and owner_min_hours==12 and limit==24:
        limit=owner_min_hours
    bad = []
    for u in units:
        if not isinstance(u, dict):
            bad.append({"reason": "unit_invalid"})
            continue
        g = str(u.get("grade") or "").strip().upper()
        kind = str(u.get("kind") or "").strip().lower()
        hl = None
        if g == "C":
            reason = "C_grade"
        elif g not in ("A", "B"):
            reason = "grade_unknown"
        elif kind and cat_kind and kind != cat_kind:
            reason = "kind_conflict"
        elif (kind or cat_kind) not in ("food", "goods"):
            reason = "kind_unknown"
        elif (kind or cat_kind) == "goods":
            reason = "goods_not_A" if g != "A" else None
        else:
            exp = u.get("expires_at")
            if type(exp) not in (int, float) or not math.isfinite(exp) or exp <= 0:
                reason = "expiry_invalid"
            else:
                hl = (exp - now_ts) / 3600.0
                reason = f"short_expiry<{limit:g}h" if hl < limit else None
        if reason:
            bad.append({"unit": u.get("unit"), "grade": g or None, "kind": kind or cat_kind or None,
                        "hours_left": round(hl, 3) if hl is not None else None, "reason": reason})
    return (False, bad) if bad else (True, None)


OWNER_ORDERS = "restock_owner_orders.json"
OWNER_GOODS_USAGE = "market_input/owner_goods_usage.jsonl"
OWNER_GOODS_TTL = 24 * 3600
_USAGE_MAX_BYTES = 1024 * 1024


def item_key(row):
    name = unicodedata.normalize("NFKC", str(row.get("name") or "")).casefold()
    leaf = str(row.get("market_category") or "").rsplit(">", 1)[-1]
    item = str(row.get("standard_item") or "").strip()
    if row.get("kind") == "food":
        if re.search(r"두유|베지밀", name) and leaf == "우유/두유":
            item = "두유"
        elif leaf == "우유/두유" and "우유" in name and not re.search(r"우유(?:맛|크림)|주스.{0,30}골라", name):
            item = "우유"
        elif re.search(r"햇반|오뚜기밥|즉석[ ]*밥", name) and not re.search(r"호박차|보리차|현미차|누룽지|소스|양념", name):
            item = "즉석밥"
        elif leaf == "곡물" and re.search(r"백미|햅쌀|청무|새청무|씻어.{0,5}쌀|(?<![가-힣])쌀", name):
            item = "쌀"
    value = item if item.casefold() not in ("", "unknown", "미분류") else ("leaf:" + leaf if leaf else "")
    if not value or value == "leaf:unknown":
        return None
    return str(row.get("kind") or "") + ":" + re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", value).casefold())


def _item_map():
    root = "data/catalog-map/"
    with open(root + "latest.json", encoding="utf-8-sig") as f:
        rel = json.loads(f.read(16384))["run"]
    if not re.fullmatch(r"runs/\d{8}T\d{6}\.\d{6}Z", rel):
        raise ValueError("invalid catalog run")
    table = {}
    with open(root + rel + "/catalog_map.csv", encoding="utf-8-sig", newline="") as f:
        for i,row in enumerate(csv.DictReader(f)):
            sku = row["sku"]
            if i >= 12000 or sku in table:
                raise ValueError("invalid catalog rows")
            table[sku] = (item_key(row), row.get("name") or sku)
    return table


def _item_conflict(inventory, sku, items, now):
    target = items.get(sku)
    if not target or not target[0]:
        raise ValueError("requested item not mapped")
    active = set()
    for u in inventory["units"]:
        exp = u.get("expires_at")
        if u.get("expired") or u.get("is_expired") or type(exp) in (int,float) and 0 < exp <= now:
            continue
        held = u.get("sku")
        if not isinstance(held,str) or not held:
            raise ValueError("owned SKU missing")
        active.add(held)
    if sku in active:
        return []
    conflict = []
    for held in sorted(active):
        if held not in items or not items[held][0]:
            raise ValueError("owned SKU not mapped")
        if items[held][0] == target[0]:
            conflict.append(items[held][1])
    return conflict


def _item_block(conflict):
    return {"ok":False,"blocked":"one_sku_per_item","reason":"품목 1종 원칙 — 이미 " + ", ".join(conflict[:3]) + " 보유"}


def _owner_approval(sku, qty, owned, now, usage=None):
    if not isinstance(sku, str) or not re.fullmatch(r"G[0-9a-fA-F]{8}", sku):
        return None
    try:
        with open(OWNER_ORDERS, encoding="utf-8") as f:
            doc = json.loads(f.read(256 * 1024))
        if not isinstance(doc, dict):
            return None
        if sku in (doc.get("excluded_skus") or []):
            return None
        matching = [x for x in (doc.get("orders") or []) if isinstance(x, dict) and x.get("sku") == sku
                    and x.get("source") == "owner" and x.get("pinned") is True]
        if (len(matching) == 1 and type(matching[0].get("qty")) is int
                and 1 <= matching[0]["qty"] <= 3 and qty <= matching[0]["qty"] - owned):
            return ("owner_pinned", None)
        active = []
        for x in (doc.get("owner_approved_goods") or []):
            if not isinstance(x, dict) or x.get("sku") != sku:
                continue
            stamp, limit = x.get("approved_at"), x.get("qty")
            if type(stamp) is int and 0 <= now - stamp < OWNER_GOODS_TTL and type(limit) is int and 1 <= limit <= 3:
                active.append((stamp, limit))
        if len(active) != 1:  # Never stack overlapping approvals.
            return None
        stamp, limit = active[0]
        if qty > limit:
            return None
        if usage is not None:
            usage.seek(0)
            raw = usage.read(_USAGE_MAX_BYTES + 1)
            if len(raw) > _USAGE_MAX_BYTES or raw and not raw.endswith(b"\n"):
                return None
            spent = 0
            for line in raw.splitlines():
                r = json.loads(line)
                if not isinstance(r, dict):
                    return None
                if r.get("sku") == sku and r.get("approved_at") == stamp:
                    n = r.get("qty")
                    if type(n) is not int or not 1 <= n <= 3:
                        return None
                    spent += n
            if qty > limit - spent:
                return None
        return ("owner_approval_24h", stamp)
    except (OSError, ValueError, TypeError, RecursionError):
        return None


def _goods_cap_block(max_goods, current):
    return {"ok": False, "blocked": f"max_total_goods_units({max_goods}), current={current}",
            "reason": f"비식품 {max_goods}개 상한 — 사장 결재 필요",
            "message": "유효한 사장 결재를 운영방·직원 채팅에서 요청해 주세요. 손님 채널에는 요청하지 마세요."}



_GOODS_GROUP_DEFAULTS = {"가전": 2, "가구": 2, "생활용품": 6}
def _load_shop_category_map():
    try:
        return _doc("app/market-control/shop_category_map.json", cap=512*1024)
    except Exception:
        return {}

def _goods_group(sku, name, cmap=None):
    cmap = _load_shop_category_map() if cmap is None else cmap
    ov = cmap.get("sku_overrides") or {}
    if isinstance(ov, dict) and sku in ov:
        return str(ov[sku])
    nm = str(name or "").lower()
    groups = cmap.get("groups") or {}
    for gname in ("가전", "가구", "생활용품"):
        kws = groups.get(gname) or []
        if any(str(k).lower() in nm for k in kws if k):
            return gname
    return "생활용품"

def _goods_group_limits(policy):
    raw = (policy or {}).get("goods_group_limits")
    if isinstance(raw, dict):
        out = dict(_GOODS_GROUP_DEFAULTS)
        for k, v in raw.items():
            if isinstance(k, str) and type(v) is int and v >= 0:
                out[k] = v
        return out
    return dict(_GOODS_GROUP_DEFAULTS)

def _goods_limit_reason(inventory, sku, qty, policy, items, cmap=None):
    units = inventory.get("units")
    if not isinstance(units, list) or any(not isinstance(u, dict) for u in units):
        raise ValueError("inventory units are not verifiable")
    goods_units = [u for u in units if str(u.get("kind") or "").strip().lower() == "goods"]
    max_total = max(0, int((policy or {}).get("max_total_goods_units", 9)))
    if len(goods_units) + qty > max_total:
        return "goods_limit"
    cmap = _load_shop_category_map() if cmap is None else cmap
    sku_name = items[sku][1] if isinstance(items, dict) and sku in items else ""
    grp = _goods_group(sku, sku_name, cmap)
    grp_cap = _goods_group_limits(policy).get(grp)
    if grp_cap is not None:
        grp_count = sum(1 for u in goods_units if _goods_group(u.get("sku") or "", u.get("name") or "", cmap) == grp)
        if grp_count + qty > grp_cap:
            return "goods_group_limit"
    return None

def _grade_cost_caps(sku, grades, now):
    # One fresh snapshot per check. Follow the telemetry writer's 24 h contract.
    try:
        doc = _doc("app/market-control/moving_avg_costs.json", cap=512*1024)
    except (OSError, ValueError, RecursionError):
        return None
    stamp, ttl = doc.get("updated_at"), doc.get("ttl_seconds")
    window, mult = doc.get("window_hours"), doc.get("cap_multiplier")
    if (type(stamp) is not int or not 0 < stamp <= now
            or type(ttl) is not int or not 0 <= now - stamp < ttl <= 86400
            or type(window) is not int or window != 24
            or type(mult) not in (int, float) or mult != 1.10):
        return None
    costs = doc.get("costs")
    entry = costs.get(sku) if isinstance(costs, dict) else None
    if not isinstance(entry, dict):
        return None
    averages = {grade: entry.get(grade) for grade in grades}
    if any(type(avg) is not int or not 0 < avg <= PAY_LIMIT // WEI for avg in averages.values()):
        return None
    # Exact ceil(avg * 1.10), without floating-point rounding past an integer.
    return {grade: (avg * 11 + 9) // 10 for grade, avg in averages.items()}


def _food_cost_reason(q, sku, goods):
    # Called after quote quality/quantity and actual charge have been verified.
    units = q.get("units")
    if units is None:
        units = q["quote"]["units"]
    grades = [str(u["grade"]).strip().upper() for u in units]
    if any(u.get("sku", sku) != sku for u in units):
        return "quote_unit_sku_mismatch"
    if len(units) == 1:
        # The verified goods subtotal is the actual unit charge, excluding fees.
        nominal = units[0].get("cost", goods)
        if type(nominal) is not int or nominal <= 0:
            return "quote_unit_cost_unverified"
        charges = [max(goods, nominal)]
    else:
        # Never substitute an average for the unknown individual charges.
        charges = [u.get("cost") for u in units]
        if any(type(n) is not int or n <= 0 for n in charges) or sum(charges) != goods:
            return "quote_unit_cost_unverified"
    caps = _grade_cost_caps(sku, grades, time.time())
    if caps is None:
        return "cost_cap_unverified"
    if any(cost > caps[grade] for cost, grade in zip(charges, grades)):
        return "cost_above_cap"
    return None


def _inventory_limits(inventory, sku):
    units = inventory.get("units")
    if not isinstance(units, list) or any(not isinstance(u, dict) for u in units):
        raise ValueError("inventory units are not verifiable")
    return (sum(u.get("sku") == sku for u in units),
            sum(str(u.get("kind") or "").strip().lower() == "goods" for u in units))


def _complete_supply(c, h, quote, kit):
    pay = quote["pay"]
    tx = kit.pay(pay["to"], int(pay["wei"]), pay.get("data", "0x"), role="shop")
    z = c.post("/api/supply", json={"quote": quote.get("quote", quote), "tx_hash": tx}, headers=h)
    return {"ok": z.is_success, "tx_hash": tx, "confirm": z.json()}


import hashlib
import urllib.error
import urllib.request

QUEUE = "restock_order_queue.json"
REVIEW = "market_input/restock_demand_review.json"
JOURNAL = "market_input/supply_batch_progress.jsonl"
PAUSED = {'ok':False, 'blocked':'allow_restock=false',
          'message':'사장님이 사입을 꺼 두었습니다. 다시 켜질 때까지 supply_stock·restock 관련 조회를 하지 말고 손님 응대와 판매에 집중하세요.'}
WEI = 10**15
PAY_LIMIT = 5_000_000 * WEI
SKU_PATTERN = re.compile(r"[GS][a-f0-9]{8}")


def _doc(path, cap=256*1024):
    with open(path,"rb") as f:
        raw=f.read(cap+1)
    if len(raw)>cap:
        raise ValueError("document too large")
    doc=json.loads(raw)
    if not isinstance(doc,dict):
        raise ValueError("invalid document")
    return doc


def _options(args):
    args={} if args is None else args
    if not isinstance(args,dict) or set(args)-{"exclude_skus","max_items","qty_override"}:
        raise ValueError("invalid batch arguments")
    excludes=args.get("exclude_skus",[])
    limit=args.get("max_items",7)
    overrides=args.get("qty_override",{})
    if (not isinstance(excludes,list) or len(excludes)>50 or not isinstance(overrides,dict)
            or len(overrides)>12 or type(limit) is not int or not 1<=limit<=12):
        raise ValueError("invalid batch arguments")
    if any(not isinstance(s,str) or not SKU_PATTERN.fullmatch(s) for s in [*excludes,*overrides]):
        raise ValueError("invalid SKU")
    if any(type(q) is not int or not 1<=q<=3 for q in overrides.values()):
        raise ValueError("invalid quantity")
    return set(excludes),limit,overrides


def _candidates(excluded, overrides, now):
    owner=_doc(OWNER_ORDERS)
    excluded=excluded|set(owner.get("excluded_skus",[]))
    result={}
    approved=set()
    for row in owner.get("owner_approved_goods",[]):
        sku=row.get("sku")
        qty=overrides.get(sku,row.get("qty"))
        if (type(qty) is int and qty>=1 and type(row.get("approved_at")) is int
                and 0<=now-row["approved_at"]<OWNER_GOODS_TTL and _owner_approval(sku,qty,0,now)):
            result[sku]=(qty,"approved")
            approved.add(sku)
    for row in owner.get("orders",[]):
        sku=row.get("sku")
        if row.get("source")=="owner" and row.get("pinned") is True and sku not in approved:
            target=row.get("qty")
            qty=overrides.get(sku,target)
            if type(qty) is int and type(target) is int and 1<=qty<=target<=3:
                result[sku]=(qty,"pinned")
    auto_status="verified"
    try:
        queue=_doc(QUEUE)
        review=_doc(REVIEW,2_000_000)
        if (review.get("mode")!="spec_review_only" or not 0<=now-review["updated_at"]<=300
                or queue.get("updated_by")!="auto-ops-predict" or queue.get("catalog_run")!=review.get("catalog_run")):
            raise ValueError("unverified automatic queue")
        evidence={r["sku"]:r for r in review["recommendations"] if r["inquiry_buyers"]>0 and r["stock"]==0}
        for row in queue["orders"]:
            sku=row["sku"]
            if sku in result or sku not in evidence:
                continue
            baseline=row.get("qty")
            if type(baseline) is not int or not 1<=baseline<=2:
                continue
            qty=overrides.get(sku,min(baseline,evidence[sku]["qty"]))
            if type(qty) is int and 1<=qty<=min(2,evidence[sku]["qty"]):
                result[sku]=(qty,"auto")
        if not any(source=="auto" for _,source in result.values()):
            auto_status="no_queue_sku_with_current_spec_evidence"
    except (OSError,ValueError,TypeError,KeyError):
        auto_status="queue_or_spec_review_unverified"
    return [(s,q,source) for s,(q,source) in result.items() if isinstance(s,str)
            and SKU_PATTERN.fullmatch(s) and s not in excluded],auto_status


def _write_event(journal,event):
    line=(json.dumps(event,separators=(",",":"))+"\n").encode("ascii")
    journal.seek(0,os.SEEK_END)
    if journal.tell()+len(line)>_USAGE_MAX_BYTES or journal.write(line)!=len(line):
        raise OSError("batch journal cannot be extended")
    os.fsync(journal.fileno())


def _journal_state(journal,window):
    journal.seek(0)
    raw=journal.read(_USAGE_MAX_BYTES+1)
    if len(raw)>_USAGE_MAX_BYTES or raw and not raw.endswith(b"\n"):
        raise ValueError("invalid batch journal")
    skus,quotes,pending=set(),set(),set()
    paid=0
    for line in raw.splitlines():
        row=json.loads(line)
        stage=row["stage"]
        if stage=="start":
            if row["window"]==window:
                skus.add(row["sku"])
        elif stage=="pay":
            key=row["quote"]
            if key in quotes:
                raise ValueError("duplicate quote in journal")
            quotes.add(key)
            pending.add(key)
            if row["window"]==window:
                paid+=row["wei"]
        elif stage=="confirmed":
            pending.remove(row["quote"])
        else:
            raise ValueError("unknown batch journal stage")
    return skus,quotes,pending,paid


def _get(c,path,h=None):
    response=c.get(path,headers=h) if h else c.get(path)
    response.raise_for_status()
    return response.json()


class _Response:
    def __init__(self,status,raw):
        self.status_code,self.raw=status,raw
        self.is_success=200<=status<300

    def json(self):
        return json.loads(self.raw)

    def raise_for_status(self):
        if not self.is_success:
            raise OSError(f"HTTP {self.status_code}")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


class _Client:
    def __init__(self,base):
        if str(base).rstrip("/")!="https://market.ourolabs.ai":
            raise ValueError("unexpected market host")
        self.base=base.rstrip("/")
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),_NoRedirect())

    def _request(self,path,headers,payload):
        request=urllib.request.Request(self.base+path,data=payload,headers=headers)
        try:
            response=self.opener.open(request,timeout=5)
        except urllib.error.HTTPError as e:
            response=e
        with response:
            raw=response.read(2_000_001)
            if len(raw)>2_000_000:
                raise ValueError("market response too large")
            return _Response(response.code,raw)

    def get(self,path,headers=None):
        return self._request(path,headers or {},None)

    def post(self,path,headers,**kwargs):
        return self._request(path,{**headers,"content-type":"application/json"},
                             json.dumps(kwargs["json"]).encode())


def _balance(inv):
    result=inv.get("balance")
    if type(result) is not int or result<0:
        raise ValueError("inventory balance unknown")
    return result


def _active_window(doc):
    if doc.get("open") is not True:
        return None
    start,end,now=(doc[k] for k in ("opens_at","closes_at","now"))
    if any(type(x) is not int for x in (start,end,now)) or not start<=now<end:
        raise ValueError("invalid window")
    return (doc["round"],start,end), end-now


def _auto_held(inv,sku,items,conflicts):
    if conflicts or any(u["sku"]==sku for u in inv["units"]):
        return True
    def alias(pair):
        key,name=pair
        if key in ("food:연두부","food:순두부","food:찌개두부","food:찌개용두부","food:부침두부","food:부침용두부"):
            return "food:두부"
        if key=="food:과일" and "사과" in name and not re.search(r"주스|사과맛|잼|퓨레|칩|식초|과자",name):
            return "food:사과"
        return key
    return any(alias(items[u["sku"]])==alias(items[sku]) for u in inv["units"])


class _NoPay(Exception):
    pass


def _owner_min_hours(sku,source,kind):
    if source!="pinned" or kind!="food":
        return None
    owner=_doc(OWNER_ORDERS)
    if owner.get("updated_by")!="owner" or sku in owner.get("excluded_skus",()):
        return None
    rows=[x for x in owner["orders"] if x.get("sku")==sku and x.get("source")=="owner" and x.get("pinned") is True]
    if len(rows)==1 and type(rows[0].get("min_hours")) is int and rows[0]["min_hours"]==12:
        return 12
    return None


def _quote(c,h,sku,qty,window,deadline,pace,meta):
    for attempt in range(2):
        delay=max(0,pace[0]-time.monotonic())
        if time.monotonic()+delay+20>=deadline:
            return None,"window_or_budget"
        if delay:
            time.sleep(delay)
        if not _window_matches(c,window,deadline):
            return None,"window_or_budget"
        if _doc("policy.json").get("allow_restock") is not True:
            return None,"allow_restock=false"
        started=time.monotonic()
        pace[0]=started+10.25
        response=c.post("/api/supply",json={"sku":sku,"qty":qty},headers=h)
        if response.status_code!=429:
            return (response,started),None
        meta["quote_429_count"]=meta.get("quote_429_count",0)+1
        try:
            wait=response.json().get("wait")
        except (ValueError,AttributeError):
            wait=None
        if type(wait) in (int,float) and math.isfinite(wait) and wait>0:
            pace[0]=max(pace[0],time.monotonic()+wait)
        if attempt or time.monotonic()+max(0,pace[0]-time.monotonic())+20>=deadline:
            break
    return None,"quote_http_429"


def _quote_cost(q,wei,qty,list_price):
    goods,storage,total=(q.get(k) for k in ("goods","storage","total"))
    extras=[q.get(k,0) for k in ("forum_fees","fees")]
    if (any(type(n) is not int or n<0 for n in (goods,storage,total,*extras))
            or goods<=0 or total!=goods+storage+sum(extras) or wei!=total*WEI
            or type(list_price) is not int or list_price<=0):
        raise _NoPay("quote_cost_unverified")
    return {"goods_credits":goods,"storage_credits":storage,"other_credits":sum(extras),
            "list_price_credits":list_price,"goods_over_list":goods>qty*list_price}


def _one(c,h,kit,journal,window,deadline,row,items,catalog,quotes,reserved,pace,meta):
    sku,qty,source=row
    if time.monotonic()+20>=deadline:
        return "blocked","time_budget",0
    p=_doc("policy.json")
    if p.get("allow_restock") is not True:
        return "blocked","allow_restock=false",0
    inv=_get(c,"/api/inventory",h)
    owned,goods=_inventory_limits(inv,sku)
    floor=int(p.get("cash_floor_credits",0))
    if _balance(inv)<=floor:
        return "blocked","cash_floor",0
    product=catalog.get(sku,{})
    kind=product.get("kind")
    if kind not in ("food","goods") or any(u.get("kind") not in ("food","goods") for u in inv["units"]):
        return "blocked","kind_unverified",0
    if source=="pinned":
        qty-=owned  # Pinned quantities are desired stock levels, not increments.
        if qty<=0:
            return "blocked","owner_target_stock_met",0
    if owned+qty>min(3,int(p.get("max_units_per_sku",3))):
        return "blocked","sku_limit",0
    conflict=_item_conflict(inv,sku,items,time.time())
    gate=pack_gate(items[sku][1],kind,"",p)
    if gate["blocked"] and (source=="auto" or not _owner_approval(sku,qty,owned,time.time())):
        return "blocked",gate["warning"],0
    if source=="auto" and _auto_held(inv,sku,items,conflict):
        return "blocked","one_sku_per_item" if conflict else "auto_stock_held",0
    if conflict or source=="approved":
        if not _owner_approval(sku,qty,owned,time.time()):
            return "blocked","one_sku_per_item" if conflict else "approval_unavailable",0
    if kind=="goods":
        gl_reason=_goods_limit_reason(inv,sku,qty,p,items)
        if gl_reason:
            return "blocked",gl_reason,0
    meta["qty_quoted"]=qty
    quoted,error=_quote(c,h,sku,qty,window,deadline,pace,meta)
    if error:
        return ("failed" if error=="quote_http_429" else "blocked"),error,0
    response,quote_start=quoted
    if response.status_code!=402:
        return "failed","quote_http_"+str(response.status_code),0
    q=response.json()
    food_hours=_min_food_hours(p.get("min_food_hours"))
    valid,rejected=_inspect_quote_units(q,time.time(),cat_kind=kind,min_food_hours=food_hours,expected_qty=qty,
                                        owner_min_hours=_owner_min_hours(sku,source,kind))
    if not valid:
        return "blocked",rejected[0]["reason"],0
    pay=q["pay"]
    wei=int(pay["wei"])
    if not 0<wei<=PAY_LIMIT or reserved+wei>PAY_LIMIT:
        return "blocked","pay_limit",0
    try:
        cost=_quote_cost(q,wei,qty,product.get("list_price"))
    except _NoPay as exc:
        return "blocked",str(exc),0
    meta.update(cost)
    if kind=="food":
        reason=_food_cost_reason(q,sku,cost["goods_credits"])
        if reason:
            return "blocked",reason,0
    if cost["goods_over_list"]:
        return "blocked","goods_cost_above_list",0
    quote_payload=q.get("quote",q)
    quote_id=q.get("quote_id") or (quote_payload.get("quote_id") if isinstance(quote_payload,dict) else None)
    key=hashlib.sha256(json.dumps(quote_id or quote_payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    if key in quotes:
        return "blocked","duplicate_quote",0
    credits=(wei+WEI-1)//WEI
    sent=False
    warnings=[]

    def before_pay(usage):
        nonlocal sent
        if time.monotonic()-quote_start>=120:
            raise _NoPay("quote_expired")
        latest=_doc("policy.json")
        if latest.get("allow_restock") is not True:
            raise _NoPay("allow_restock=false")
        if not _window_matches(c,window,deadline):
            raise _NoPay("window_or_budget")
        if time.monotonic()-quote_start>=120:
            raise _NoPay("quote_expired")
        live=_get(c,"/api/inventory",h)
        if _balance(live)-credits<=int(latest.get("cash_floor_credits",0)):
            raise _NoPay("cash_floor")
        live_owned,live_goods=_inventory_limits(live,sku)
        if live_owned+qty>min(3,int(latest.get("max_units_per_sku",3))):
            raise _NoPay("sku_limit")
        if kind=="goods":
            gl_reason=_goods_limit_reason(live,sku,qty,latest,items)
            if gl_reason:
                raise _NoPay(gl_reason)
        if any(u.get("kind") not in ("food","goods") for u in live["units"]):
            raise _NoPay("kind_unverified")
        conflicts=_item_conflict(live,sku,items,time.time())
        if source=="auto" and _auto_held(live,sku,items,conflicts):
            raise _NoPay("one_sku_per_item" if conflicts else "auto_stock_held")
        approval=None
        if source!="auto":
            approval=_owner_approval(sku,qty,live_owned,time.time(),usage)
            expected="owner_approval_24h" if source=="approved" else "owner_pinned"
            if not approval or approval[0]!=expected:
                raise _NoPay("one_sku_per_item" if conflicts else "approval_unavailable")
        packaging=pack_gate(items[sku][1],kind,"",latest,owner=approval is not None)
        if packaging["blocked"]:
            raise _NoPay(packaging["warning"])
        if packaging["warning"]:
            warnings.append(packaging["warning"])
        valid,bad=_inspect_quote_units(q,time.time(),cat_kind=kind,
                                       min_food_hours=_min_food_hours(latest.get("min_food_hours")),expected_qty=qty,
                                       owner_min_hours=_owner_min_hours(sku,source,kind))
        if not valid:
            raise _NoPay(bad[0]["reason"])
        if (time.monotonic()-quote_start>=120 or time.monotonic()+20>=deadline
                or _doc("policy.json").get("allow_restock") is not True):
            raise _NoPay("stopped_before_payment")
        if kind=="food":
            reason=_food_cost_reason(q,sku,cost["goods_credits"])
            if reason:
                raise _NoPay(reason)
        if source=="approved":
            record=(json.dumps({"sku":sku,"approved_at":approval[1],"qty":qty},separators=(",",":"))+"\n").encode("ascii")
            usage.seek(0,os.SEEK_END)
            if usage.tell()+len(record)>_USAGE_MAX_BYTES or usage.write(record)!=len(record):
                raise OSError("owner approval journal cannot be extended")
            os.fsync(usage.fileno())
        _write_event(journal,{"stage":"pay","window":list(window),"sku":sku,"quote":key,"wei":wei})
        quotes.add(key)
        sent=True

    try:
        # Same cross-tool lock as supply_stock, from fresh inventory through confirmation.
        with open(OWNER_GOODS_USAGE,"a+b",buffering=0) as usage:
            usage.seek(0)
            msvcrt.locking(usage.fileno(),msvcrt.LK_NBLCK,1)
            before_pay(usage)
            result=_complete_supply(c,h,q,kit)
            if result.get("ok") is not True:
                return "uncertain","confirmation_failed",wei
            _write_event(journal,{"stage":"confirmed","quote":key})
            return "bought","confirmed"+(" · "+" · ".join(warnings) if warnings else ""),wei
    except _NoPay as e:
        return "blocked",str(e),0
    except Exception:
        if sent:
            return "uncertain","payment_or_confirmation_unverified",wei
        raise


def _window_matches(c,window,deadline):
    if time.monotonic()+20>=deadline:
        return False
    active=_active_window(_get(c,"/api/restock"))
    return bool(active and active[0]==window and active[1]>20 and time.monotonic()+20<deadline)


def _execute(c,h,kit,journal,window,deadline,rows,auto_status,limit):
    seen,quotes,pending,reserved=_journal_state(journal,list(window))
    if pending:
        return {"ok":False,"blocked":"unresolved_prior_payment","message":"이전 미확정 송금을 대조하기 전에는 재시도하지 않습니다."}
    first=_balance(_get(c,"/api/inventory",h))
    items=_item_map()
    catalog=_get(c,"/api/catalog")
    if isinstance(catalog,dict):
        catalog=catalog.get("items") or catalog.get("catalog")
    catalog={r["sku"]:r for r in catalog}
    results=[]
    total=uncertain=0
    slots=0
    pace=[0.0]
    for row in rows:
        if slots>=limit:
            break
        sku,qty,source=row
        meta={}
        if sku in seen:
            status,reason,paid="blocked","duplicate_sku_window",0
        else:
            _write_event(journal,{"stage":"start","window":list(window),"sku":sku})
            seen.add(sku)
            try:
                status,reason,paid=_one(c,h,kit,journal,window,deadline,row,items,catalog,quotes,reserved,pace,meta)
            except (ValueError,TypeError,KeyError,OSError):
                status,reason,paid="failed","prepayment_verification_failed",0
        results.append({"sku":sku,"source":source,"qty_requested":qty,"status":status,
                        "reason":reason,"confirmed_credits":paid/WEI if status=="bought" else 0,**meta})
        if status!="blocked":
            slots+=1
        reserved+=paid
        if status=="bought":
            total+=paid
        if status=="uncertain":
            uncertain+=paid
            break  # Continuing after a possible debit risks stale cash/stock and duplicate payment.
        if reason in ("cash_floor","post_quote_cash_floor","time_budget","window_or_budget","allow_restock=false","stopped_before_payment"):
            break
    try:
        after=_balance(_get(c,"/api/inventory",h)) if time.monotonic()+6<deadline else None
    except (ValueError,TypeError,KeyError,OSError):
        after=None
    table="SKU | 결과 | 사유\n"+"\n".join(f"{r['sku']} | {r['status']} | {r['reason']}" for r in results)
    return {"ok":uncertain==0,"rows":results,"table":table,"confirmed_total_credits":total/WEI,
            "uncertain_total_credits":uncertain/WEI,"balance_before":first,"balance_after":after,
            "auto_status":auto_status}


def run(args,kit):
    try:
        policy=_doc("policy.json")
        if policy.get("allow_restock") is False:
            return PAUSED.copy()
        if policy.get("allow_restock") is not True:
            return {"ok":False,"blocked":"invalid_restock_policy"}
        excludes,limit,overrides=_options(args)
        started=time.monotonic()
        c=_Client(kit.market)
        active=_active_window(_get(c,"/api/restock"))
        if not active:
            return {"ok":False,"blocked":"closed"}
        window,left=active
        deadline=min(started+140,time.monotonic()+left)
        if time.monotonic()+20>=deadline:
            return {"ok":False,"blocked":"window_or_budget"}
        rows,auto_status=_candidates(excludes,overrides,int(time.time()))
        if not rows:
            return {"ok":True,"rows":[],"confirmed_total_credits":0,"auto_status":auto_status}
        h={"authorization":"Bearer "+kit.token("shop")}
        with open(JOURNAL,"a+b",buffering=0) as journal:
            journal.seek(0)
            msvcrt.locking(journal.fileno(),msvcrt.LK_NBLCK,1)
            return _execute(c,h,kit,journal,window,deadline,rows,auto_status,limit)
    except (OSError,ValueError,TypeError,KeyError) as e:
        return {"ok":False,"blocked":"batch_verification_failed","error":type(e).__name__}
