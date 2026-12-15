import csv, json, math, msvcrt, os, re, time, unicodedata
import urllib.error, urllib.request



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

class _Response:
    def __init__(self,status,raw):
        self.status_code,self.raw=status,raw
        self.is_success=200<=status<300
        self.text=raw.decode('utf-8',errors='replace')

    def json(self):
        return json.loads(self.raw)

    def raise_for_status(self):
        if not self.is_success:
            raise OSError(f"HTTP {self.status_code}")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


class _Client:
    def __init__(self,base,timeout=40):
        if str(base).rstrip("/")!="https://market.ourolabs.ai":
            raise ValueError("unexpected market host")
        self.base=base.rstrip("/")
        self.timeout=timeout
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),_NoRedirect())

    def __enter__(self):
        return self

    def __exit__(self,*args):
        pass

    def _request(self,path,headers,payload):
        request=urllib.request.Request(self.base+path,data=payload,headers=headers)
        try:
            response=self.opener.open(request,timeout=self.timeout)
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


def _min_food_hours(value):
    try:
        hours = float(value)
    except (TypeError, ValueError, OverflowError):
        return 24.0
    return max(24.0, hours) if math.isfinite(hours) else 24.0


def _inspect_quote_units(q, now_ts, *, cat_kind=None, min_food_hours=24.0, expected_qty=None):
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


def _supply_guarded(c, h, q, kit, sku, qty, goods_qty, max_goods, p, quote_credits, items, cat_kind, min_hours, category=''):
    # Serialize all supply payments so two autonomous calls cannot pick different SKUs.
    # If payment/confirmation is uncertain the debit is not reset automatically.
    paying = False
    try:
        with open(OWNER_GOODS_USAGE, "a+b", buffering=0) as journal:
            journal.seek(0)
            msvcrt.locking(journal.fileno(), msvcrt.LK_NBLCK, 1)
            try:
                inv = c.get("/api/inventory", headers=h)
                inv.raise_for_status()
                live = inv.json()
                owned, current = _inventory_limits(live, sku)
                if owned + qty > min(3,int(p.get("max_units_per_sku", 3))):
                    return {"ok": False, "blocked": "sku_limit"}
                balance, floor = int(live.get("balance", 0)), int(p.get("cash_floor_credits", 0))
                if balance - quote_credits < floor:
                    return {"ok": False, "blocked": "post_quote_cash_floor", "balance": balance,
                            "quote_credits": quote_credits, "cash_floor_credits": floor}
                now = time.time()
                conflicts = _item_conflict(live,sku,items,now)
                valid, rejected = _inspect_quote_units(q,now,cat_kind=cat_kind,min_food_hours=min_hours,expected_qty=qty)
                if not valid:
                    return {"ok":False,"skipped":"quote_quality_filter","reason":rejected[0]["reason"],
                            "rejected_units":rejected,"retry":False}
                need_goods_approval = bool(goods_qty and current + goods_qty > max_goods)
                with open("policy.json",encoding="utf-8") as policy_file:
                    latest=json.load(policy_file)
                if latest.get("allow_restock") is not True:
                    return {"ok":False,"blocked":"allow_restock=false"}
                gate=pack_gate(items[sku][1],cat_kind,category,latest)
                approval=None
                if gate["over"] or conflicts or need_goods_approval:
                    approval=_owner_approval(sku,qty,owned,now,journal)
                if gate["over"]:
                    if approval is None:
                        return {"ok":False,"blocked":"pack_limit","reason":gate["warning"],"limits":gate["over"]}
                    gate=pack_gate(items[sku][1],cat_kind,category,latest,owner=True)
                warning={"pack_warning":gate["warning"]} if gate["warning"] else {}
                if not conflicts and not need_goods_approval and not gate["over"]:
                    paying = True
                    return {**_complete_supply(c,h,q,kit),**warning}
                if approval is None:
                    return _item_block(conflicts) if conflicts else _goods_cap_block(max_goods, current)
                basis, stamp = approval
                if basis == "owner_approval_24h":
                    row = {"sku": sku, "approved_at": stamp, "qty": qty}
                    record = (json.dumps(row, separators=(",", ":")) + "\n").encode("ascii")
                    journal.seek(0, os.SEEK_END)
                    if journal.tell() + len(record) > _USAGE_MAX_BYTES:
                        raise OSError("owner approval journal is full")
                    if journal.write(record) != len(record):
                        raise OSError("incomplete approval debit")
                    os.fsync(journal.fileno())
                paying = True
                result = _complete_supply(c, h, q, kit)
                return {**result, "approved_by": "owner", "approval_basis": basis, **warning}
            finally:
                try:
                    journal.seek(0)
                    msvcrt.locking(journal.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass  # Closing the descriptor also releases the lock.
    except (OSError, ValueError, TypeError, AttributeError):
        if paying:
            raise  # Do not report a payment as blocked if its result is uncertain.
        return {"ok": False, "blocked": "owner_approval_unavailable",
                "reason": "사장 결재 또는 최신 재고를 확인하지 못해 송금하지 않았습니다."}


def run(args, kit):
    try:
        with open("policy.json", encoding="utf-8") as f:
            p = json.load(f)
    except Exception as e:
        return {"ok": False, "error": "policy: " + str(e)}
    if isinstance(p, dict) and p.get("allow_restock") is False:
        return {"ok": False, "blocked": "allow_restock=false", "message": '사장님이 사입을 꺼 두었습니다. 다시 켜질 때까지 supply_stock·restock 관련 조회를 하지 말고 손님 응대와 판매에 집중하세요.'}
    sku = args.get("sku")
    qty = int(args.get("qty", 0))
    min_food_hours = _min_food_hours(args.get("min_food_hours"))
    if not sku or qty < 1 or qty > 20:
        return {"ok": False, "error": "invalid"}
    h = {"authorization": "Bearer " + kit.token("shop")}
    with _Client(kit.market,timeout=40) as c:
        i = c.get("/api/inventory", headers=h)
        i.raise_for_status()
        d = i.json()
        try:
            owned, cur_goods = _inventory_limits(d, sku)
        except (ValueError, AttributeError):
            return {"ok": False, "blocked": "inventory_unavailable"}
        if int(d.get("balance", 0)) < int(p.get("cash_floor_credits", 0)):
            return {"ok": False, "blocked": "cash_floor"}
        if owned + qty > min(3,int(p.get("max_units_per_sku", 3))):
            return {"ok": False, "blocked": "sku_limit"}
        try:
            items = _item_map()
            conflict = _item_conflict(d,sku,items,time.time())
        except (OSError, ValueError, TypeError, KeyError, csv.Error):
            return {"ok":False,"blocked":"item_mapping_unverified","reason":"도감 품목 또는 실재고 매핑을 확인하지 못해 송금하지 않았습니다."}
        if conflict and not _owner_approval(sku,qty,owned,time.time()):
            return _item_block(conflict)
        # Policy may be synced by the manager, but it cannot raise the owner's autonomous ceiling.
        max_goods = max(0, min(2, int(p.get("max_total_goods_units", 2))))
        cat_kind = None
        category = ''
        try:
            _cr = c.get("/api/catalog")
            if _cr.is_success:
                _cd = _cr.json()
                _cl = _cd if isinstance(_cd, list) else (_cd.get("items") or _cd.get("catalog") or [])
                _ci = next((x for x in _cl if isinstance(x, dict) and x.get("sku") == sku), None)
                cat_kind = str((_ci or {}).get("kind") or "").lower()
                category = str((_ci or {}).get("category") or "")
        except Exception:
            pass
        gate=pack_gate(items[sku][1],cat_kind or items[sku][0].split(":",1)[0],category,p)
        if gate["blocked"] and not _owner_approval(sku,qty,owned,time.time()):
            return {"ok":False,"blocked":"pack_limit","reason":gate["warning"],"limits":gate["over"]}
        if cat_kind == "goods" and cur_goods + qty > max_goods and not _owner_approval(sku, qty, owned, time.time()):
            return _goods_cap_block(max_goods, cur_goods)
        w = c.get("/api/restock")
        w.raise_for_status()
        if not w.json().get("open"):
            return {"ok": False, "blocked": "closed"}
        r = c.post("/api/supply", json={"sku": sku, "qty": qty}, headers=h)
        if r.status_code != 402:
            return {"ok": False, "status": r.status_code, "body": r.text[:300]}
        try:
            q = r.json()
        except ValueError:
            q = None
        ok_quote, bad_units = _inspect_quote_units(
            q, time.time(), cat_kind=cat_kind, min_food_hours=min_food_hours, expected_qty=qty
        )
        if not ok_quote:
            return {"ok": False, "skipped": "quote_quality_filter", "reason": bad_units[0]["reason"],
                    "rejected_units": bad_units, "retry": False,
                    "message": "송금하지 않았습니다. 이 품목을 재시도하지 말고 다음 후보를 확인하세요."}
        units = q.get("units") or q["quote"]["units"]
        quoted_goods = sum(str(u.get("kind") or cat_kind or "").strip().lower() == "goods" for u in units)
        pay = q["pay"]
        quote_credits = int(int(pay["wei"]) // (10 ** 15))
        bal_now = int(d.get("balance", 0))
        floor_now = int(p.get("cash_floor_credits", 0))
        if bal_now - quote_credits < floor_now:
            return {"ok": False, "blocked": "post_quote_cash_floor", "balance": bal_now, "quote_credits": quote_credits, "cash_floor_credits": floor_now}
        if quoted_goods:
            # Catalog or quote kind fallback cannot bypass the same authorization.
            if cur_goods + quoted_goods > max_goods and not _owner_approval(sku, qty, owned, time.time()):
                return _goods_cap_block(max_goods, cur_goods)
        return _supply_guarded(c, h, q, kit, sku, qty, quoted_goods, max_goods, p, quote_credits,
                               items, cat_kind or str(units[0].get('kind') or ''), min_food_hours, category)
