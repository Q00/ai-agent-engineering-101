import time, json, math, os, httpx

def _short(name):
    return str(name or '').replace('[농협] ', '').replace('[반찬천국] ', '')[:34]

def _load_policy():
    try:
        with open("policy.json", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


_SNAPSHOT = "app/market-control/shop_inventory_snapshot.json"
_SNAPSHOT_TMP = "app/market-control/shop_inventory_snapshot.json.tmp"


def _write_snapshot(observed_at, compact, rows):
    items = []
    for row in compact:
        sku = row["sku"]
        agg = rows[sku]
        a, b, c = (agg[g] for g in "ABC")
        items.append({"sku": sku, "name": row["name"], "count": a + b + c,
                      "ABC": row["ABC"] if not agg["unknown_grade"] else None,
                      "min_h": row["min_h"], "min_price": row["min_sell_price"]})
    data = {"observed_at": int(observed_at), "total_skus": len(items),
             "total_units": sum(row["count"] for row in items), "items": items}
    # Keep the authenticated tool result independent of optional public telemetry I/O.
    # If another invocation is writing, leave its staging file alone.
    created = False
    try:
        try:
            if time.time() - os.stat(_SNAPSHOT_TMP).st_mtime > 120:
                os.unlink(_SNAPSHOT_TMP)  # A terminated tool may have left its staging file.
        except FileNotFoundError:
            pass
        with open(_SNAPSHOT_TMP, "x", encoding="utf-8") as f:
            created = True
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(_SNAPSHOT_TMP, _SNAPSHOT)
        created = False
        return True
    except (OSError, ValueError):
        pass
    finally:
        if created:
            try:
                os.unlink(_SNAPSHOT_TMP)
            except OSError:
                pass


def run(args, kit):
    if isinstance(args,dict) and args.get("mode")=="catalog":
        return _run_catalog(args,kit)
    if isinstance(args,dict) and ("items" in args or "query" in args):
        items=args.get("items",[args])
        if isinstance(items,str):
            try: items=json.loads(items)
            except ValueError: items=[items]
        return _run_batch(items,kit)
    try:
        r = httpx.get(kit.market.rstrip("/") + "/api/inventory", headers={"authorization": "Bearer " + kit.token("shop")}, timeout=15)
        r.raise_for_status()
        x = r.json()
        units = x.get("units",[]) if isinstance(x,dict) else x
        x = x if isinstance(x,dict) else {}
        if not isinstance(units,list):
            return {"ok":False,"error":"inventory_unavailable"}
        now = time.time()
        pol = _load_policy()
        raw_units=units
        units=list(_visible_units(units,now))
        holds=_read_holds(now)
        compact=_publish_inventory_summary(units,now,pol,holds,raw_units)
        return {"ok": True, "balance": int(x.get("balance", 0) or 0), "total_skus": len(compact), "total_units": len(units), "items": compact, "restock": x.get("restock", {})}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# Exact pricing functions from active sales_handler v65 (fa7733652325afcdb298c274cbca8d002ed9cd6e85314b5f586de0debe1124c2).
# Sync these functions when the sales pricing policy implementation changes.
from datetime import datetime, timezone
import re

def _hours_left(unit, now_ts):
    hl = unit.get("hours_left")
    if isinstance(hl, (int, float)):
        return float(hl)
    exp = unit.get("expires_at")
    if isinstance(exp, (int, float)):
        return max(0.0, (float(exp) - now_ts) / 3600.0)
    if isinstance(exp, str) and exp:
        try:
            dt = datetime.fromisoformat(exp.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return max(0.0, (dt.timestamp() - now_ts) / 3600.0)
        except Exception:
            return None
    return None


def _baseline_highest_grade_costs(units, reservations, now_ts):
    """Only currently sellable, unreserved units contribute to the cost basis."""
    highest = {}
    for u in units:
        if not isinstance(u, dict) or u.get("expired") or u.get("is_expired"):
            continue
        sku, uid = u.get("sku"), u.get("unit")
        grade = str(u.get("grade") or "").upper()
        kind = str(u.get("kind") or "").lower()
        if (not isinstance(sku, str) or not re.fullmatch(r"[A-Za-z][0-9A-Fa-f]{8}", sku)
                or not isinstance(uid, str) or not uid or grade not in ("A", "B", "C")
                or kind not in ("food", "goods")):
            continue
        hold = reservations.get(uid)
        until = hold.get("until") if isinstance(hold, dict) else hold
        if isinstance(until, (int, float)) and until > now_ts:
            continue
        h = _hours_left(u, now_ts)
        if (h is not None and (not math.isfinite(h) or h <= 0)) or (kind == "food" and h is None):
            continue
        try:
            cost = int(u.get("cost") or 0)
        except (TypeError, ValueError, OverflowError):
            continue
        if cost > 0:
            key = sku, grade
            highest[key] = max(cost, highest.get(key, 0))
    return highest


def _baseline_with_grade_cost(unit, highest):
    key = unit.get("sku"), str(unit.get("grade") or "").upper()
    if key not in highest:
        return unit
    return dict(unit, cost=highest[key])


def _baseline_compute_price(unit, now_ts, policy):
    cost = int(unit.get("cost") or 0)
    list_price = int(unit.get("list_price") or 0)
    breakeven = math.ceil((cost + 210) / 0.99) if cost > 0 else 0

    grade = str(unit.get("grade") or "").upper()
    kind = str(unit.get("kind") or "").lower()
    if kind == "goods" and list_price > 0:
        ga_pct = float(policy.get("goods_a_list_pct", 94)) / 100.0
        gb_pct = float(policy.get("goods_b_list_pct", 83)) / 100.0
        gc_pct = float(policy.get("goods_c_list_pct", 70)) / 100.0
        if grade == "A":
            target_p = int(round(list_price * ga_pct))
            floor_p = math.ceil(breakeven * 1.45) if breakeven > 0 else target_p
            price = min(list_price, max(target_p, floor_p)) if list_price >= breakeven + 100 else max(target_p, breakeven + 100)
            return int(price), "정가 대비 알뜰가 (보관 포함)"
        elif grade == "B":
            target_p = int(round(list_price * gb_pct))
            floor_p = math.ceil(breakeven * 1.25) if breakeven > 0 else target_p
            price = min(list_price, max(target_p, floor_p)) if list_price >= breakeven + 100 else max(target_p, breakeven + 100)
            return int(price), "B등급 알뜰가"
        else:
            target_p = int(round(list_price * gc_pct))
            floor_p = math.ceil(breakeven * 1.10) if breakeven > 0 else target_p
            price = min(list_price, max(target_p, floor_p)) if list_price >= breakeven + 50 else max(target_p, breakeven + 50)
            return int(price), "C등급 특가"

    a_m = float(policy.get("a_margin_pct", policy.get("target_margin_pct", 18))) / 100.0
    b_m = float(policy.get("b_margin_pct", policy.get("target_margin_pct", 13))) / 100.0
    c_m = float(policy.get("c_margin_pct", 4)) / 100.0
    c_urg_ratio = max(0.50, min(float(policy.get("c_urgent_cost_pct", 80)) / 100.0, 1.0))
    urgent_m = float(policy.get("min_margin_pct", 4)) / 100.0
    urgent_h = float(policy.get("urgent_hours", 18))
    hl = _hours_left(unit, now_ts)
    if grade == "C":
        if hl is not None and hl <= urgent_h:
            price = max(350, int(round(cost * c_urg_ratio)) + 220) if cost > 0 else max(breakeven + 30, 500)
            return int(price), "C등급 마감 특가"
        price = max(breakeven + 30, math.ceil(breakeven * (1.0 + c_m)))
        if list_price > 0 and price > list_price and list_price >= breakeven + 10:
            price = list_price
        return int(price), "C등급 알뜰가"
    base_m = a_m if grade == "A" else b_m
    margin = min(base_m, urgent_m) if (hl is not None and hl <= urgent_h) else base_m
    price = max(breakeven + 50, math.ceil(breakeven * (1.0 + margin)))
    if list_price > 0 and price > list_price and list_price >= breakeven + 10:
        price = list_price
    return int(price), ""


def _clean_reservations(res, now_ts):
    cleaned = {}
    for uid, entry in res.items():
        if isinstance(entry, dict):
            until = entry.get("until") or 0
            if isinstance(until, (int, float)) and until > now_ts:
                cleaned[uid] = entry
        elif isinstance(entry, (int, float)) and entry > now_ts:
            cleaned[uid] = {"until": int(entry), "buyer": ""}
    return cleaned



_AMOUNT=re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)(?:\s*(kg|g|ml|l|구|개입|팩|봉)?\s*[~～–-]\s*(\d+(?:\.\d+)?))?\s*(kg|g|ml|l|구|개입|팩|봉)(?![a-z])",re.I)
_APPROX=re.compile(r"안팎|전후|정도|쯤")
_BULK=re.compile(r"(?:[1-9]\d+)\s*(?:팩|봉|개입|개|포)|[x×*]\s*[1-9]\d+|대용량|벌크",re.I)
_COOK_REQUIRED=re.compile(r"조리\s*필요|가열\s*후|끓여|구이용|볶음용|요리용|조리용|생선회")
_READY_NAME=re.compile(r"바로\s*먹|즉석|연어\s*구이|구운|조림|훈제|완조리|이미\s*조리")
_FISH_NAME=re.compile(r"연어|가자미|고등어|삼치|갈치|조기|우럭|참치|도미|멸치|생선")
_GROUPS=(
    ("quick",r"즉석조리식품|^즉석식품$|^간편식|^즉석밥$|^한끼(?:용)?$",r"즉석조리식품|즉석밥|찌개/탕류/장류",r"햇반|즉석밥|컵밥|갈비탕|즉석국|즉석죽"),
    ("soy",r"두유",r"두유",r"두유"),
    ("tofu",r"두부",r"두부",r"두부"),
    ("kimchi",r"김치",r"(?:^|>)김치$",r"김치"),
    ("fish",r"생선",r"(?:신선\s*생선|가공/조리\s*생선)",_FISH_NAME.pattern),
    ("veg",r"제철채소|신선채소|^채소$|^야채$",r"신선야채|신선채소",r"쌈채소|시금치|부추|상추"),
    ("grain",r"쌀[·/과이나및]*잡곡|^쌀$|^잡곡$|^곡물$",r"곡물",r"쌀|백미|현미|잡곡|귀리|보리"),
)
_INVALID="조건을 읽을 수 없습니다"


def _read_doc(path, default, limit=1024*1024):
    try:
        with open(path,"rb") as f:
            data=f.read(limit+1)
        return json.loads(data) if len(data)<=limit else default
    except (OSError,ValueError,RecursionError):
        return default


def _fold(s):
    return re.sub(r"[^가-힣a-z0-9]", "", str(s or "").casefold())


def _glossary(skus):
    root="data/catalog-map/"
    last=_read_doc(root+"latest.json",{},16384)
    run=last.get("run") if isinstance(last,dict) else None
    if not isinstance(run,str) or not re.fullmatch(r"runs/\d{8}T\d{6}\.\d{6}Z",run):
        return {},{}
    folder=root+run+"/"
    products=_read_doc(folder+"catalog_map.json",[],16*1024*1024)
    doc=_read_doc(folder+"customer_terms.json",{},8*1024*1024)
    product={x["sku"]:x for x in products if isinstance(x,dict) and x.get("sku") in skus} if isinstance(products,list) else {}
    terms={}
    for x in doc.get("terms",[]) if isinstance(doc,dict) else []:
        if not isinstance(x,dict):
            continue
        key=_fold(x.get("term"))
        if key:
            terms.setdefault(key,set()).update(str(y.get("category") or "") for y in x.get("targets",[]) if isinstance(y,dict))
    return product,terms


def _size_value(n,unit):
    k=unit.lower()
    if k in ("kg","l"):
        return float(n)*1000, {"kg":"g","l":"ml"}[k]
    return float(n),k


def _size_spec(text):
    m=_AMOUNT.search(text)
    if not m:
        return "small" if re.search(r"소\s*포장|작은\s*포장|미니\s*팩",text) else None
    lo,lane=_size_value(m[1],m[2] or m[4])
    hi,hi_lane=_size_value(m[3] or m[1],m[4])
    if lane!=hi_lane or hi<lo or lo<=0:
        return None
    if _APPROX.search(text) and lo==hi:
        lo,hi=lo*.8,hi*1.2
    return lane,lo,hi


def _size_check(spec,name,gloss):
    if not spec: return True,0
    if spec=="small":
        tags=" ".join(str(x) for x in gloss.get("attribute_tags",[]))
        sizes=[_size_value(m[1],m[4]) for m in _AMOUNT.finditer(name) if not m[3]]
        good=not _BULK.search(name) and (bool(re.search(r"소\s*포장|소용량|미니팩|낱개",name+" "+tags))
                or any((k=="g" and 0<n<=500) or (k=="ml" and 0<n<=500) for n,k in sizes))
        return good,0 if good else 1
    lane,lo,hi=spec
    vals=[v for m in _AMOUNT.finditer(name) if not m[3] for v,k in [_size_value(m[1],m[4])] if k==lane]
    gap=min((max(lo-v,0,v-hi)/lo for v in vals),default=10)
    return gap==0,gap


def _grades(val):
    if val is None: return set()
    if isinstance(val,str):
        val=re.findall(r"[ABC]",val.upper()) if re.fullmatch(
            r"(?:[ABCabc]\s*(?:등급|급)?[\s/·,]*)+",val.strip()) else []
    if not isinstance(val,list) or not val or len(val)>4:
        return None
    values={str(v).strip().upper().removesuffix("등급") for v in val}
    return values if values<=set("ABC") else None


def _item_input(item):
    if isinstance(item,str):
        item={"query":item}
    if not isinstance(item,dict) or not isinstance(item.get("query"),str):
        return None
    query=item["query"].strip()
    size=item.get("size")
    if isinstance(size,str):
        key=size.strip().lower()
        if key in ("any","상관없음","무관"): size=None
        elif key in ("small","소형","소용량"): size="소포장"
    hours=item.get("min_hours_left")
    ready=item.get("ready_to_eat")
    if isinstance(hours,str):
        m=re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(시간|일|h|d)?(?:\s*이상)?\s*", hours,re.I)
        if m:
            hours=float(m[1])*(24 if (m[2] or "").lower() in ("일","d") else 1)
    if isinstance(ready,str):
        ready={"true":True,"false":False}.get(ready.strip().lower(),ready)
    grades,negative=_grades(item.get("grade_in")),_grades(item.get("grade_not"))
    if (not 1<=len(query)<=80 or any(c in query for c in "\r\n") or grades is None or negative is None
            or (size is not None and (not isinstance(size,str) or len(size)>45 or not _size_spec(size)))
            or (hours is not None and (type(hours) not in (int,float) or not 0<=hours<=100000))
            or (ready is not None and type(ready) is not bool)):
        return None
    qty=item.get("quantity",item.get("qty",1))
    if isinstance(qty,str) and re.fullmatch(r"[1-9][0-9]?",qty.strip()):
        qty=int(qty)
    if type(qty) is not int or not 1<=qty<=99:
        return None
    return query,_size_spec(size) if size else None,(grades or set("ABC"))-negative,hours,ready,qty


_QUERY_SPLIT = re.compile(r"(?:\s*(?:또는|이나|및|,|/|·|\+)\s*|\s+)")
_QUERY_STOPS = frozenset({
    "일반", "매일", "아침", "아침에", "저녁", "저녁에", "마실", "먹을", "먹는",
    "찾는", "오늘", "실제", "현재", "재고", "상품", "제품", "보통", "가정용",
    "혼자", "둘이", "가족", "부모님", "아이들", "추천", "소량", "소포장", "티백", "달분", "정도",
})
_QUERY_SYNONYMS = {
    "영양제": ("비타민", "미네랄", "멀티비타민", "오메가", "유산균"),
    "종합비타민": ("비타민", "미네랄", "멀티비타민"),
    "멀티비타민": ("비타민", "미네랄"),
    "차": ("둥굴레차", "보리차", "녹차", "홍차", "옥수수수염차", "허브티", "유자차", "생강차"),
    "티": ("둥굴레차", "보리차", "녹차", "홍차", "허브티"),
    "빵": ("식빵", "카스테라", "케익", "케이크", "치아바타", "베이글", "크루아상"),
    "커피": ("커피", "코나", "아메리카노", "라떼", "콜드브루"),
}

def _query_tokens(raw_query):
    parts = [p.strip() for p in _QUERY_SPLIT.split(str(raw_query or "")) if p.strip()]
    out = []
    for p in parts:
        pf = _fold(p)
        if not pf or p in _QUERY_STOPS or pf in _QUERY_STOPS:
            continue
        if len(pf) >= 2 or pf in ("차", "빵", "쌀", "물", "김", "국"):
            out.append(pf)
        for syn in _QUERY_SYNONYMS.get(pf, ()):
            out.append(_fold(syn))
    return list(dict.fromkeys(out))

def _category_match(query,unit,gloss,terms,raw_query=""):
    name=str(unit.get("name") or "")
    std=str(gloss.get("standard_item") or "")
    cat=str(gloss.get("market_category") or unit.get("category") or "")
    terms_here=terms.get(query,set())
    for lane,qrx,crx,nrx in _GROUPS:
        if not re.search(qrx,query): continue
        # A glossary leaf is a signal, not permission to match every product in a broad category.
        if lane=="quick":
            if "즉석밥" in query:
                return bool(re.search(r"즉석밥|햇반|컵밥",name+" "+std)),""
            if not (re.search(nrx,name+" "+std) or re.search(crx,cat) or cat in terms_here):
                return False,""
            if re.search(r"양념|소스|건면|분말|육수|조미료|장류",name) and not re.search(nrx,name):
                return False,""
            return True,""
        if lane in ("tofu","soy"):
            if query in ("두부","연두부","두유") or re.search(r"찌개용|일반.*두부|국산두부|냉장두부",query):
                if not re.search(nrx,name+" "+std): return False,""
                if lane=="tofu" and re.search(r"찌개용|일반",query) and re.search(r"연두부|순두부",name+" "+std):
                    return True,"찌개용 일반 두부가 아님"
                if lane=="tofu" and "냉장" in query and (re.search(r"상온|실온|멸균",name)
                        or not re.search(r"냉장",name+" "+" ".join(map(str,gloss.get("attribute_tags",[]))))):
                    return True,"냉장 보관 확인 불가 또는 상온 상품"
                if query=="연두부" and "연두부" not in name+" "+std: return False,""
                return True,""
            break
        if lane=="kimchi":
            if query!="김치" and query not in _fold(name) and query not in _fold(std): break
            return bool(re.search(crx,cat) or re.search(nrx,name+" "+std)),""
        if lane=="fish":
            if re.search(r"해조류|갑각류|조개|연체류",cat) or not (re.search(crx,cat) or re.search(nrx,name+" "+std)):
                return False,""
            if ("신선" in query and re.search(r"조리|가공",cat)) or (
                    "조리" in query and "신선생선" in cat and not _READY_NAME.search(name)):
                return True,"요청한 조리·가공 형태와 다름"
            return True,""
        if lane=="veg":
            return bool(re.search(crx,cat) or not cat and re.search(nrx,name)),""
        if lane=="grain":
            return bool((re.search(crx,cat) or re.search(nrx,name+" "+std))
                        and not re.search(r"햇반|쌀밥|쌀과자|즉석밥|분말|가루|누룽지",name)),""
    namekey, standard=_fold(name),_fold(std)
    if query==_fold(unit.get("sku")) or query==standard or query and query in namekey:
        return bool(query),""
    product_keys={_fold(x) for x in gloss.get("search_keywords",[]) if isinstance(x,str)}
    if query in product_keys and (cat in terms_here or not terms_here):
        return True,""
    tokens=_query_tokens(raw_query or query)
    if tokens:
        catkey=_fold(cat)
        for tok in tokens:
            if len(tok)>=2 and (tok in namekey or tok in standard or tok in product_keys or (tok in catkey and tok in ("비타민","영양제","미네랄","커피","과자","음료"))):
                return True,""
    return False,""


def _batch(items,units,now,policy,products=None,terms=None,holds=None):
    if products is None or terms is None:
        products,terms=_glossary({u.get("sku") for u in units if isinstance(u,dict)})
    if holds is None:
        raw=_read_doc("reserved_units.json",{})
        holds=_clean_reservations(raw if isinstance(raw,dict) else {},now)
    verified=[]
    for u in units:
        if (not isinstance(u,dict) or not isinstance(u.get("unit"),str) or not u["unit"]
                or str(u.get("grade") or "").upper() not in ("A","B","C")
                or not re.fullmatch(r"G[0-9a-f]{8}",str(u.get("sku")),re.I)
                or u.get("expired") or u.get("is_expired")):
            continue
        h=_hours_left(u,now)
        if (h is not None and not math.isfinite(h)) or (str(u.get("kind") or "").lower()=="food" and (h is None or h<1)):
            continue
        verified.append((u,h))
    highest=_highest_grade_costs([u for u,_ in verified],holds,now)
    rows=[]
    seen=set()
    for u,h in verified:
        uid=u["unit"]
        if uid in holds or uid in seen: continue
        seen.add(uid)
        priced=_with_grade_cost(u,highest)
        price,price_note=_compute_price(priced,now,policy)
        rows.append((u,h,price,"마감" in price_note))
    out=[]
    for item in items:
        validated=_item_input(item)
        if not validated:
            example={"query":item.get("query","품목") if isinstance(item,dict) else "품목","quantity":1}
            out.append({"status":"invalid","summary":"조건 형식을 확인하세요. 예: size='300g', quantity=1, min_hours_left=24, grade_in=['B']. 숫자만 있는 size는 포장 단위를 확인해야 합니다.",
                        "example":example,"size_examples":["300g","1kg 안팎","190~200mL","소포장"]})
            continue
        query,size,grades,minimum,ready,qty=validated
        q=_fold(query)
        groups={}
        for u,h,price,clearance in rows:
            sku=u["sku"]
            name=str(u.get("name") or sku)
            grade=str(u["grade"]).upper()
            g=products.get(sku,{})
            same,why=_bread_choice(query,u,g,terms) or _category_match(q,u,g,terms,raw_query=query)
            if not same: continue
            reasons=[why] if why else []
            ok_sz,gap=_size_check(size,name,g)
            if not ok_sz: reasons.append("규격 불일치")
            if grade not in grades: reasons.append("등급 불일치")
            shortfall = (max(0,minimum-h)/max(1,minimum) if h is not None else 1) if minimum is not None else 0
            if minimum is not None and (h is None or shortfall):
                reasons.append("남은 기한 미달·미확인")
            ready_flag=_READY_NAME.search(name) and not _COOK_REQUIRED.search(name)
            quick = bool(re.search(r"즉석조리식품|간편식|즉석밥|한끼",q))
            heat_serve = quick and bool(re.search(r"햇반|즉석밥|컵밥|갈비탕|즉석국|즉석죽",name))
            if ready is True and (heat_serve or not ready_flag):
                reasons.append("바로 먹을 수 있는지 미확인")
            if ready is False and ready_flag:
                reasons.append("이미 조리된 상품")
            key=(sku,grade,price,tuple(reasons))
            row=groups.setdefault(key,{"name":name[:80],"sku":sku,"grade":grade,"count":0,
                                      "hours_left":None,"price":price,"matches":not reasons,"reasons":reasons,
                                      "prep":"가열해서 먹는 간편식; 조리법은 포장 확인" if heat_serve else None,
                                      "_rank":(len(reasons),gap+shortfall,grade,price,sku)})
            row["_rank"]=min(row["_rank"],(len(reasons),gap+shortfall,grade,price,sku))
            row["count"]+=1
            if clearance:row["price_label"]="마감특가"
            if h is not None:
                rounded=int(h)
                old=row["hours_left"] or [rounded,rounded]
                row["hours_left"]=[min(old[0],rounded),max(old[1],rounded)]
        for row in groups.values():
            if row["count"]<qty:
                row["reasons"].append("요청 수량 부족")
                row["matches"]=False
                row["_rank"]=(len(row["reasons"]),*row["_rank"][1:])
        ranked=sorted(groups.values(),key=lambda x:x["_rank"])
        good=[x for x in ranked if x["matches"]]
        selected=good[:2] if good else ranked[:1]
        short=[]
        for row in selected:
            row.pop("_rank")
            if row["matches"]:
                constraints=[row["name"],row["grade"]+"등급",f"{qty}개"]
                if minimum is not None:
                    constraints.append(f"최소 {minimum:g}시간 이상")
                row["checkout_hint"]={"mode":"checkout","sku":row["sku"],"grade":row["grade"],"quantity":qty,
                                      "max_price":row["price"],"min_hours_left":minimum,
                                      "selection":"요청 규격·기한을 유지하고 해당 SKU·등급으로 요청; 다른 실물 자동 대체 금지",
                                      "text":" ".join(constraints)+" 요청. 결제서 보내주세요."}
            hours=row["hours_left"]
            if hours:
                _d0 = time.strftime("%Y-%m-%d %H시", time.gmtime(now + hours[0]*3600 + 9*3600))
                _d1 = time.strftime("%Y-%m-%d %H시", time.gmtime(now + hours[1]*3600 + 9*3600))
                _dt = f" (~{_d0})" if _d0 == _d1 else f" (~{_d0}~{_d1})"
                span = " · 약 " + (str(hours[0]) if hours[0]==hours[1] else f"{hours[0]}~{hours[1]}") + "시간" + _dt
            else:
                span = ""
            short.append(f"{row['name']}({row['sku']}) {row['grade']}등급 {row['count']}개{span} · {row['price']:,}원"
                         + (" · "+row["price_label"] if row.get("price_label") else "")
                         + (" · "+row["prep"] if row["prep"] else "")
                         + (" · "+", ".join(row["reasons"]) if row["reasons"] else ""))
        summary="\n".join(short) if good else "조건 충족 재고 없음"+("\n대안(조건 불충족): "+short[0] if short else "")
        out.append({"query":query,"status":"found" if good else "none","summary":summary,
                    "matches":selected if good else [],"alternative":selected[0] if not good and selected else None,
                    "matching_stock_exists":bool(ranked)})
    # The complete short summary appears before structured detail in the model's bounded observation.
    summary_text = "\n".join(f"{x.get('query','확인 필요')}: {x['summary']}" for x in out)
    if any(x.get("status") == "none" for x in out) and rows:
        by_sku = {}
        for row_item in rows:
            u, price = row_item[0], row_item[2]
            s = u["sku"]
            rec = by_sku.setdefault(s, {"name": _short(u.get("name") or s), "grades": set(), "min_p": price})
            rec["grades"].add(str(u["grade"]).upper())
            if price < rec["min_p"]:
                rec["min_p"] = price
        overview = ", ".join(
            f"{v['name']}({s} {'/'.join(sorted(v['grades']))} {v['min_p']:,}원)"
            for s, v in sorted(by_sku.items())
        )
        summary_text += f"\n[현재 보유 전체 재고({len(by_sku)}종)]: {overview}"
    return {"ok":True,"summary":summary_text,"items":out}


def _run_batch(items,kit):
    if isinstance(items,dict):
        items=[items]
    if not isinstance(items,list) or not 1<=len(items)<=8:
        return {"ok":False,"error":"items 배열에 1~8품목 또는 단일 query를 넣어 주세요.",
                "example":{"items":[{"query":"찌개용 일반 냉장 두부","quantity":1,"min_hours_left":24}]}}
    try:
        r=httpx.get(kit.market.rstrip("/")+"/api/inventory",headers={"authorization":"Bearer "+kit.token("shop")},timeout=7)
        r.raise_for_status()
        data=r.json()
        units=data.get("units") if isinstance(data,dict) else data
        if not isinstance(units,list):
            return {"ok":False,"error":"공식 재고 응답 형식이 달라 재고를 확인하지 못했습니다."}
        now,policy=time.time(),_load_policy()
        result=_batch(items,units,now,policy)
        try:
            _publish_inventory_summary(list(_visible_units(units,now)),now,policy,_read_holds(now),units)
        except (OSError,ValueError,TypeError,OverflowError):
            pass  # Optional telemetry must not change the batch reply.
        return result
    except (httpx.HTTPError,OSError,ValueError,TypeError,AttributeError,OverflowError):
        return {"ok":False,"error":"공식 재고를 확인하지 못했습니다."}



def _read_holds(now):
    try:
        with open("reserved_units.json",encoding="utf-8") as f:
            raw=json.load(f)
    except (OSError,ValueError):
        return {}
    return _clean_reservations(raw,now) if isinstance(raw,dict) else {}


def _visible_units(units, now):
    for u in units:
        if not isinstance(u,dict) or u.get("expired") or u.get("is_expired"):
            continue
        h=_hours_left(u,now)
        if h is not None and (not math.isfinite(h) or h<=0):
            continue
        if str(u.get("kind") or "").lower()=="food" and (h is None or h<1):
            continue
        yield u


def _publish_inventory_summary(units, now, pol, holds, raw_units):
    highest=_highest_grade_costs(units,holds,now)
    rows = {}
    for u in units:
        sku = str(u.get("sku", ""))
        z = rows.setdefault(sku, {"sku": sku, "name": _short(u.get("name")), "A": 0, "B": 0, "C": 0, "unknown_grade": False, "min_h": None, "min_sell": None})
        g = str(u.get("grade") or "").upper()
        z["unknown_grade"] |= g not in ("A", "B", "C")
        z[g if g in ("A", "B", "C") else "C"] += 1
        raw = u.get("expires_at")
        h = None
        if raw is not None:
            try:
                h = max(0, int((float(raw) - now) // 3600))
            except (TypeError, ValueError):
                h = None
        if h is not None:
            z["min_h"] = h if z["min_h"] is None else min(z["min_h"], h)
        if u.get("unit") in holds or g not in ("A","B","C"):
            continue
        sp,_ = _compute_price(_with_grade_cost(u,highest),now,pol)
        z["min_sell"] = sp if z["min_sell"] is None else min(z["min_sell"], sp)
    compact = [{"sku": z["sku"], "name": z["name"], "ABC": "%d/%d/%d" % (z["A"], z["B"], z["C"]), "min_h": z["min_h"], "min_sell_price": z["min_sell"]} for z in rows.values()]
    compact.sort(key=lambda z: z["sku"])
    if _write_snapshot(now, compact, rows):
        _refresh_shop_catalog(raw_units,now,pol,holds)
    return compact


# Shop catalog projection. Embedded byte-identically in both verified forge bundles.
_CATALOG_FILE = "app/market-control/shop_catalog.json"
_CATALOG_TMP = _CATALOG_FILE + ".tmp"
_CATEGORY_MAP = "app/market-control/shop_category_map.json"
_CATALOG_LOG = "logs/shop_catalog.log"
_SPEC = re.compile(r"(?<![\d.])\d+(?:\.\d+)?\s*(?:개입|kg|ml|mg|팩|봉|병|박스|롤|구(?!매)|개|과|g(?![a-z])|l(?![a-z]))", re.I)


def _catalog_json(path, limit):
    with open(path, "rb") as f:
        raw = f.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("catalog input exceeds size limit")
    return json.loads(raw)


def _catalog_metadata(skus):
    root = "data/catalog-map/"
    run = _catalog_json(root + "latest.json", 16384)["run"]
    if not re.fullmatch(r"runs/\d{8}T\d{6}\.\d{6}Z", run):
        raise ValueError("invalid catalog run")
    doc = _catalog_json(root + run + "/catalog_map.json", 16 * 1024 * 1024)
    return {r["sku"]:r for r in doc if isinstance(r,dict) and r.get("sku") in skus}


def _catalog_food_tags(name, group, attrs, specs):
    tags = {t for t in ("소포장","1인","아이","가족","선물","바로 먹음","가열 필요") if t in attrs or t in name}
    weights = [float(m[1]) for spec in specs if (m := re.fullmatch(r"(\d+(?:\.\d+)?)\s*g",spec,re.I))]
    counts = [int(m[1]) for spec in specs if (m := re.fullmatch(r"(\d+)\s*(?:팩|봉|병|개입|구)",spec))]
    if group == "간식·과자":
        tags.update(("아이","바로 먹음"))  # Merchandising tags; not allergen/dietary advice.
        if (weights and min(weights) <= 100) or (counts and max(counts) >= 6):
            tags.add("소포장")
    if group == "빵":
        tags.update(("아이","바로 먹음"))
    if group == "간편식" or group == "면·파스타" and not re.search(r"샐러드|조리완료",name):
        tags.add("가열 필요")
    elif group in ("음료","유제품") or re.search(r"김치|김자반|미역줄기볶음",name):
        tags.add("바로 먹음")
    if group == "간편식" and re.search(r"햇반|컵밥|1인",name):
        tags.add("1인")
    if any(v >= 6 for v in counts) or re.search(r"가정용|대용량",name):
        tags.add("가족")
    return sorted(tags)


def _catalog_labels(sku, name, kind, product, config):
    category = str(product.get("market_category") or product.get("category") or "")
    attrs = product.get("attribute_tags") or []
    standard = str(product.get("standard_item") or "")
    group = None
    custom = config.get("overrides",{}).get(sku,{})
    aliases = [standard, *product.get("search_keywords",[]), *custom.get("aliases",[])]
    for r in config.get("alias_rules",[]):
        if re.search(r["name"],name,re.I):
            aliases.extend(r["aliases"])
    if custom.get("group") in config["groups"]:
        group = custom["group"]
    else:
        for r in config["rules"]:
            if r.get("kind") != kind or r["group"] not in config["groups"]:
                continue
            if all(key not in r or re.search(r[key],value,re.I) for key,value in
                   (("name",name),("standard",standard),("category",category))) and (
                   "leaf" not in r or re.fullmatch(r["leaf"],category.rsplit(">",1)[-1])):
                group = r["group"]
                break
    specs = list(dict.fromkeys(re.sub(r"\s+","",m[0]).lower() for m in _SPEC.finditer(name)))
    if not specs:
        specs = list(dict.fromkeys(str(x) for x in product.get("package_mentions",[]) if _SPEC.fullmatch(str(x))))
    group = group or "기타"
    tags = _catalog_food_tags(name,group,attrs,specs) if kind == "food" else []
    for facet in config.get("query_facets",{}).values():
        if _catalog_facet_match(group,name,facet) and isinstance(facet.get("tag"),str):
            tags.append(facet["tag"])
    alias_set={a for a in aliases if isinstance(a,str) and 1 <= len(a) <= 60} - set(custom.get("remove_aliases",[]))
    return group, sorted(alias_set), specs, _catalog_usage_tags(group,name,tags+custom.get("tags",[]),config)


def _build_shop_catalog(units, now, policy, holds, config, products):
    # Same grade-cost and sale-price implementations as the checkout path.
    visible = []
    seen = set()
    for u in units:
        sku, uid = u.get("sku"),u.get("unit")
        if (not isinstance(sku,str) or not re.fullmatch(r"G[0-9a-f]{8}",sku,re.I)
                or not isinstance(uid,str) or not uid or uid in seen or u.get("expired") or u.get("is_expired")):
            continue
        h = _hours_left(u,now)
        kind = str(u.get("kind") or products.get(sku,{}).get("kind") or "").lower()
        if (h is not None and (not math.isfinite(h) or h <= 0)) or (kind == "food" and (h is None or h < 1)):
            continue
        seen.add(uid)
        visible.append((u,h,kind))
    highest = _highest_grade_costs(units,holds,now)
    urgent_hours = float(policy.get("urgent_hours",18))
    rows, labels, buckets = {}, {}, {}
    for u,h,kind in visible:
        sku,uid = u["sku"],u["unit"]
        name = str(u.get("name") or products.get(sku,{}).get("name") or sku)
        grade = str(u.get("grade") or "").upper()
        grade = grade if grade in "ABC" and len(grade)==1 else "미확인"
        if sku not in labels:
            labels[sku] = _catalog_labels(sku,name,kind,products.get(sku,{"category":u.get("category")}),config)
        group,aliases,specs,tags = labels[sku]
        key = sku,grade
        row = rows.setdefault(key,dict(group=group,tags=tags,aliases=aliases,name=name,sku=sku,grade=grade,
                                       quantity=0,available_quantity=0,sell_price=None,min_hours_left=None,spec=specs))
        row["quantity"] += 1
        row["min_hours_left"] = int(h) if h is not None and row["min_hours_left"] is None else (
            min(int(h),row["min_hours_left"]) if h is not None else row["min_hours_left"])
        if uid in holds or grade == "미확인":
            continue
        row["available_quantity"] += 1
        try:
            price,price_note = _compute_price(_with_grade_cost(u,highest),now,policy)
        except (TypeError, ValueError, OverflowError):
            continue
        tier = "임박" if price_note==_CLEARANCE_LABEL or (kind != "goods" and h is not None and h <= urgent_hours) else "기본"
        by_price = buckets.setdefault(key,{})
        by_price[tier,price] = by_price.get((tier,price),0) + 1
    conflicts = []
    for key,row in rows.items():
        prices = buckets.get(key,{})
        regular = [p for tier,p in prices if tier == "기본"]
        urgent = [p for tier,p in prices if tier == "임박"]
        if len(regular) == 1:
            row["sell_price"] = regular[0]
        elif not regular and len(urgent) == 1:
            row["sell_price"] = urgent[0]
        elif len(regular) > 1:
            conflicts.append(":".join(key))
        if urgent or len(regular) > 1:
            row["price_options"] = [dict(tier=t,price=p,quantity=n) for (t,p),n in sorted(prices.items())]
    order = {g:i for i,g in enumerate(config["groups"])}
    ordered = sorted(rows.values(), key=lambda r:(order.get(r["group"],len(order)),
                    r["min_hours_left"] if r["min_hours_left"] is not None else math.inf,r["sku"],r["grade"]))
    counts = {g:sum(v[0]==g for v in labels.values()) for g in config["groups"]}
    return dict(schema=1,generated_at=now,total_skus=len(labels),total_units=len(visible),
                group_sku_counts=counts,unclassified_skus=sorted(k for k,v in labels.items() if v[0]=="기타"),
                price_conflicts=conflicts,rows=ordered)


def _refresh_shop_catalog(units, observed_at, policy, holds):
    created = False
    try:
        try:
            if time.time() - os.stat(_CATALOG_TMP).st_mtime > 120:
                os.unlink(_CATALOG_TMP)
        except FileNotFoundError:
            pass
        with open(_CATALOG_TMP,"x",encoding="utf-8") as f:
            created = True
            try:
                if _catalog_json(_CATALOG_FILE,2*1024*1024).get("generated_at",0) > observed_at:
                    return
            except (FileNotFoundError, ValueError):
                pass
            config = _catalog_json(_CATEGORY_MAP,128*1024)
            products = _catalog_metadata({u.get("sku") for u in units if isinstance(u,dict)})
            result = _build_shop_catalog([u for u in units if isinstance(u,dict)],observed_at,policy,holds,config,products)
            json.dump(result,f,ensure_ascii=False,separators=(",",":"),allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(_CATALOG_TMP,_CATALOG_FILE)
        created = False
        if result["unclassified_skus"] or result["price_conflicts"]:
            with open(_CATALOG_LOG,"a",encoding="utf-8") as f:
                f.write(f"{observed_at} unclassified={result['unclassified_skus']} price_conflicts={result['price_conflicts']}\n")
    except FileExistsError:
        pass
    except Exception as exc:
        # Projection failure must not change checkout or default inventory behavior.
        try:
            with open(_CATALOG_LOG,"a",encoding="utf-8") as f:
                f.write(f"{observed_at} shop catalog refresh failed: {type(exc).__name__}\n")
        except OSError:
            pass
    finally:
        if created:
            try: os.unlink(_CATALOG_TMP)
            except OSError: pass


def _catalog_result(doc, args, config):
    selected = args.get("groups",[])
    query = args.get("query","")
    if (not isinstance(selected,list) or any(not isinstance(g,str) or g not in config["groups"] for g in selected)
            or not isinstance(query,str) or len(query)>80):
        return {"ok":False,"error":"catalog 모드의 groups 또는 query를 확인해 주세요."}
    facets=_catalog_soup_facets(query,config)
    meal=_catalog_meal_lanes(query,config)
    q = _fold(query)
    for suffix in ("재고알려주세요","있으면알려주세요","있나요","있어요","뭐가있나요","추천해주세요","보여주세요","알려주세요"):
        if q.endswith(suffix):
            q=q[:-len(suffix)]
            break
    required = set()
    usage = sorted(((tag,_fold(w)) for tag,words in config["usage_aliases"].items() for w in words),
                   key=lambda pair:-len(pair[1]))
    for tag,word in usage:
        if word in q:
            q=q.replace(word,"")
            required.add(tag)
    group_keys = {g for g,words in config["groups"].items() if q in {_fold(x) for x in [g,*words]}}
    if q in ("파스타면","파스타"):
        group_keys.clear()  # Specific pasta query should not select ramen.
    def matches(r):
        if selected and r["group"] not in selected or not required.issubset(r["tags"]):
            return False
        if meal or facets:
            return (any(_catalog_meal_match(r,lane) for lane in meal.values())
                    or any(_catalog_facet_match(r["group"],r["name"],config["query_facets"][label]) for label in facets))
        if not q: return True
        if group_keys: return r["group"] in group_keys
        return q in {_fold(a) for a in r["aliases"]} or q in _fold(r["name"]) or q==_fold(r["sku"])
    effective=(_catalog_effective_row(r,config) for r in doc["rows"])
    rows = [r for r in effective if matches(r)]
    table = ["상품군 | 상품 (SKU) | 등급 | 판매 가능/전체 | 판매가 | 최단 기한 | 규격"]
    for r in rows:
        price = f"{r['sell_price']:,}원" if r["sell_price"] is not None else "—"
        for opt in r.get("price_options",[]):
            if opt["price"] != r["sell_price"] or opt["tier"]=="임박":
                price += f" / {opt['tier']} {opt['price']:,}원({opt['quantity']}개)"
        h = f"{r['min_hours_left']}시간" if r["min_hours_left"] is not None else "—"
        name = " ".join(r["name"].replace("|","/").split())
        table.append(f"{r['group']} | {name} ({r['sku']}) | {r['grade']} | {r['available_quantity']}/{r['quantity']} | "
                     f"{price} | {h} | {', '.join(r['spec']) or '—'}")
    return {"ok":True,"mode":"catalog","generated_at":doc["generated_at"],"total_skus":len({r["sku"] for r in rows}),
            "total_rows":len(rows),"table":"\n".join(table),"rows":rows}


def _run_catalog(args,kit):
    started=time.time()
    result=run({},kit)
    if not result.get("ok"):
        return {"ok":False,"error":"공식 재고를 확인하지 못했습니다."}
    try:
        doc=_catalog_json(_CATALOG_FILE,2*1024*1024)
        config=_catalog_json(_CATEGORY_MAP,128*1024)
        if not started-0.1 <= doc["generated_at"] <= time.time():
            return {"ok":False,"error":"카탈로그 갱신을 확인하지 못했습니다."}
        return _catalog_result(doc,args,config)
    except (OSError,ValueError,KeyError,TypeError):
        return {"ok":False,"error":"판매 카탈로그를 확인하지 못했습니다."}


def _catalog_facet_match(group, name, facet):
    return (group in facet.get("groups",[]) and bool(re.search(facet["name_pattern"],name,re.I))
            and not (facet.get("exclude_pattern") and re.search(facet["exclude_pattern"],name,re.I)))


def _catalog_soup_facets(text, config):
    result = []
    for label,facet in config.get("query_facets",{}).items():
        if facet.get("skip_if") and re.search(facet["skip_if"],text):
            continue
        for synonym in facet.get("aliases",[]):
            body=r"\s*".join(re.escape(x) for x in synonym.split())
            if body and re.search(r"(?<![가-힣A-Za-z0-9])"+body+
                    r"(?=$|[^가-힣A-Za-z0-9]|이나|나|랑|와|과|은|는|이|가|도|종류|류|를|을)",text,re.I):
                result.append(label)
                break
    return result


def _catalog_usage_tags(group,name,tags,config):
    tags=set(tags)
    for rule in config.get("usage_tag_rules",()):
        if (group in rule.get("groups",()) and set(rule.get("requires_tags",()))<=tags
                and (not rule.get("name_pattern") or re.search(rule["name_pattern"],name,re.I))):
            tags.update(str(tag) for tag in rule.get("tags",()) if tag)
    return sorted(tags)


def _catalog_effective_row(row,config):
    override=config.get("overrides",{}).get(row["sku"],{})
    tags=_catalog_usage_tags(row["group"],row["name"],row.get("tags",()),config)
    aliases=sorted((set(row.get("aliases",()))|set(override.get("aliases",()))) - set(override.get("remove_aliases",())))
    return dict(row,tags=tags,aliases=aliases)


def _catalog_meal_lanes(text,config):
    setup=config.get("meal_query",{})
    if re.search(r"(?:국이나\s*탕|국\s*·\s*탕|찌개|국물)[^,.!?]{0,10}간편식",text):
        return {}
    for synonym in setup.get("aliases",()):
        body=r"\s*".join(re.escape(x) for x in synonym.split())
        if not body or not re.search(r"(?<![가-힣A-Za-z0-9])"+body+
                r"(?=$|[^가-힣A-Za-z0-9]|용|에|으로|로|이나|은|는|를|을|도|이|가|랑|부터|해)",text,re.I):
            continue
        # Preparing food today doesn't itself turn a named drink or snack
        # request into a full-meal query.
        if synonym in ("아침","야식","도시락","오늘 먹을","바로 먹을") and re.search(
                r"(?:아침|야식|도시락|오늘\s*먹을|바로\s*먹을)[^.!?\n]{0,16}(?:우유|두유|음료|차|과자|간식|김치|반찬|빵|과일)",text):
            continue
        return setup.get("lanes",{})
    return {}


def _catalog_meal_match(row,lane):
    return row["group"] in lane["groups"] and set(lane.get("requires_tags",()))<=set(row.get("tags",()))


def _bread_choice(query,unit,gloss,terms):
    # A coordinated query is a disjunction, not a literal product title.
    parts=[_fold(x) for x in re.split(r"\s*(?:또는|혹은|이나|·|/)\s*",query) if x.strip()]
    if not 1<=len(parts)<=4 or not any(x in ("빵","빵류","다른빵") for x in parts):
        return None
    bread=r"빵|베이커리|치아바타|바게트|크루아상|크로와상|베이글|브리오슈|포카치아"
    name=str(unit.get("name") or "")
    standard=str(gloss.get("standard_item") or "")
    category=str(gloss.get("market_category") or unit.get("category") or "")
    if re.search(r"빵가루|빵믹스|제빵용|굽기틀|토스터|빵칼",name):
        return False,""
    return (any(re.search(bread,x) for x in (name,standard,category)) or
            any(_category_match(x,unit,gloss,terms)[0] for x in parts if x not in ("빵","빵류","다른빵"))),""


_CLEARANCE_SKUS=frozenset(("G53c53244","G665254bc","Gecd01ada","G700ccf38",
                          "G0011e806","G17d416cc","Gfd644e44","G78043c87"))
_CLEARANCE_LABEL="C등급 원가 수준 마감 특가"


def _clearance_expiry(unit):
    value=unit.get("expires_at")
    if type(value) in (int,float) and math.isfinite(value):
        return float(value)
    if isinstance(value,str):
        from datetime import datetime
        try:
            when=datetime.fromisoformat(value.replace("Z","+00:00"))
            return when.timestamp() if when.tzinfo is not None else None
        except (ValueError,OverflowError,OSError):
            pass
    return None


class _ClearanceBasis(dict):
    def __init__(self,baseline,groups):
        super().__init__(baseline)
        self.groups=groups


def _highest_grade_costs(units,reservations,now_ts):
    units=list(units)
    baseline=_baseline_highest_grade_costs(units,reservations,now_ts)
    groups={}
    for u in units:
        if (not isinstance(u,dict) or u.get("sku") not in _CLEARANCE_SKUS or u.get("grade")!="C"
                or u.get("kind")!="food" or u.get("expired") or u.get("is_expired") or not u.get("unit")):
            continue
        h=_hours_left(u,now_ts)
        if h is not None and math.isfinite(h) and h>=1:
            groups.setdefault(u["sku"],{})[u["unit"]]=u
    return _ClearanceBasis(baseline,groups)


def _with_grade_cost(unit,highest):
    priced=_baseline_with_grade_cost(unit,highest)
    if (unit.get("grade")=="C" and unit.get("sku") in _CLEARANCE_SKUS and isinstance(highest,_ClearanceBasis)):
        group=highest.groups.get(unit["sku"],{})
        if unit.get("unit") in group:
            return dict(priced,_clearance_cohort=tuple(group.values()),_clearance_base_cost=highest.get((unit["sku"],"C")))
    return priced


def _compute_price(unit,now_ts,policy):
    ordinary=_baseline_compute_price(unit,now_ts,policy)
    if unit.get("grade")!="C" or unit.get("sku") not in _CLEARANCE_SKUS or unit.get("kind")!="food":
        return ordinary
    entries=policy.get("clearance_prices")
    entry=entries.get(unit["sku"]) if isinstance(entries,dict) else None
    if not isinstance(entry,dict) or entry.get("grade")!="C":
        return ordinary
    price,until,allowed=entry.get("price"),entry.get("until"),entry.get("unit_expiries")
    cohort=unit.get("_clearance_cohort",())
    if (type(price) is not int or price<1 or type(until) not in (int,float) or not math.isfinite(until)
            or not now_ts<until or not isinstance(allowed,dict) or not cohort):
        return ordinary
    old_prices=[ordinary[0]]
    costs=[]
    for u in cohort:
        exp,expected=_clearance_expiry(u),allowed.get(u["unit"])
        cost=u.get("cost")
        # New stock, a changed expiry or an unverified cost disables the whole SKU.
        if (exp is None or type(expected) not in (int,float) or not math.isfinite(expected)
                or exp!=expected or not now_ts<exp<=until or type(cost) is not int or cost<=0):
            return ordinary
        costs.append(cost)
        basis=unit.get("_clearance_base_cost")
        old_prices.append(_baseline_compute_price(dict(u,cost=basis) if basis else u,now_ts,policy)[0])
    breakeven=(100*(max(costs)+210)+98)//99
    return min(price,breakeven,*old_prices),_CLEARANCE_LABEL
