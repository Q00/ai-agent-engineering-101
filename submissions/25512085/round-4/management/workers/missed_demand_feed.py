"""Read-only sales-observation inputs; publish counts, never customer records."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time
import unicodedata


FAMILIES = {
    "두부": "일반 냉장 두부|찌개용 두부|일반 두부|냉장 두부|두부 한 모|실큰두부|연두부|순두부|두부",
    "빵·치아바타": "치아바타|단팥빵|소금빵|크림빵|식빵|바게트|카스텔라|도넛|베이글|빵류|빵",
    "계란": "계란 한 판|계란|달걀|등급란|유정란|특란",
    "커피": "하와이 코나 커피|인스턴트커피|믹스커피|믹스 커피|코나|커피|드립백|콜드브루|원두",
    "차": "허브차|둥굴레차|보리차|녹차|삼각티백|티백",
    "쌀": "새청무|쌀·잡곡|백미|햅쌀|쌀|잡곡|현미|귀리|오트밀",
    "요거트": "그릭요거트|그릭 요거트|요거트|요구르트",
    "과일·사과": "제철과일|신선과일|과일|사과|딸기|귤|바나나|포도",
    "우유": "흰우유|저지방우유|저지방 우유|락토프리 우유|멸균우유|우유",
    "두유": "두유 GT|두유",
    "갈비탕": "뼈없는 갈비탕|갈비탕",
    "생수": "무라벨 생수|동원샘물|몽베스트|생수",
    "즉석밥": "오뚜기밥|오뚜기 밥|즉석 쌀밥|즉석밥|햇반|컵밥",
    "간편식": "즉석조리식품|즉석 조리식품|즉석조리|즉석식품|간편식|나물비빔밥|완조리",
    "생선": "신선생선|생선|고등어|가자미|갈치|연어|멸치|광어|순살 연어",
    "육류": "돼지갈비|돼지고기|삼겹살|소고기|쇠고기|생선·고기|고기|치킨|닭고기",
    "채소": "신선채소|신선야채|쌈채소|시금치|부추|애호박|양배추|오이|건취나물|취나물|채소|야채",
    "반찬": "반찬·젓갈|밑반찬|반찬류|반찬|미역줄기볶음|김자반",
    "김치": "포기김치|배추김치|총각김치|알타리|김치",
    "된장·찌개재료": "된장찌개양념|된장찌개 재료|찌개양념|찌개 양념|토장|청국장|된장",
    "간식·과자": "견과류|견과|시리얼|크래커|캐러멜|과자|초콜릿|카라멜",
    "면·파스타": "파스타 면|파스타|스파게티|건면|칼국수|국수|라면",
    "맥주": "맥주",
    "세탁세제": "세탁기 세제|세탁용 세제|세탁용세제|세탁 세제|세탁세제|빨래 세제|빨래세제",
    "섬유유연제": "섬유유연제|섬유 유연제",
    "주방세제": "주방 세제|주방세제|설거지 세제",
    "치약·칫솔": "치약·칫솔|치약|칫솔",
    "샴푸": "일반 샴푸|샴푸",
    "휴지·티슈": "크리넥스|화장지|물티슈|티슈|휴지",
    "생활용품": "세탁용품|청소용품|베이킹소다|과탄산소다|표백제|유리병|전구|공구 세트",
    "반려동물용품": "강아지 사료|반려견 사료|고양이 사료|배변패드|배변봉투|사료",
    "문구·사무용품": "문구·사무용품|사무용품|문구류|문구",
    "셔틀콕": "셔틀콕",
}
GOODS = set(list(FAMILIES)[list(FAMILIES).index("세탁세제"):])
SURFACE = {
    "가전":"생활용품", "생활용품":"생활용품", "차·커피":None, "간편식":"간편식",
    "간식·과자":"간식·과자","채소":"채소","유제품":None,"계란·두부":None,
    "쌀·잡곡":"쌀","면·파스타":"면·파스타","과일":"과일·사과","반찬":"반찬",
}
GROUP_MATCH = {
    "간편식":{"간편식","갈비탕","즉석밥"}, "쌀·잡곡":{"쌀"}, "계란·두부":{"계란","두부"},
    "차·커피":{"커피","차"}, "유제품":{"우유","요거트"}, "생선·고기":{"생선","육류"},
    "반찬":{"반찬","김치"}, "채소":{"채소"}, "빵":{"빵·치아바타"},
    "간식·과자":{"간식·과자"}, "과일":{"과일·사과"},
}
GENERIC = re.compile(r"요청하신\s*(?:품목|상품)|요청\s*조건|해당\s*(?:품목|상품|실물)|^현재\s*(?:판매 가능|안내할 수 있는|매장)\s*(?:실물\s*)?재고|^현재\s*(?:매장에\s*재고가\s*없습니다|취급하지\s*않는\s*상품입니다)(?:[.!?]|$)")
ASK = re.compile(r"재고|취급|있(?:나|어|습|으|는|을)|찾|필요|구매|살(?:게|까|수)|사(?:겠|고)|결제서|알려|확인|부탁|주세요|주이소|주시오|몇\s*(?:개|구)|원짜리")
NEG = re.compile(r"^(?P<label>.{1,30}?)\s*(?:은|는|을|를)?\s*(?:말고|제외|빼고|필요\s*없(?:습니다|어요|고)|찾(?:는\s*게|지)\s*아니)")
NON = re.compile(r"(?:장터(?:\s*전체)?(?:에서|에|에는)?|시장(?:에서|에|에는)?)\s*(?:현재\s*)?(?:취급하지\s*않|판매되지\s*않|판매하지\s*않|없(?:습니다|어요))|도감에(?:는|서)?\s*없|현재\s*취급하지\s*않는\s*상품입니다")
SOLD = re.compile(r"품절|소진(?:됐|되었|입니다)|(?:그|해당)\s*실물은\s*판매됐")
CONDITION = re.compile(r"조건(?:에|을|으로)?\s*(?:맞|충족|안내)|요청(?:하신)?\s*규격|상품[·과]\s*규격|포장.{0,12}(?:일치|다르|불일치)|(?:등급|기한|용량|포장)\s*(?:조건|불충족)|낱[개병]|(?:소량|소포장|더\s*작은\s*포장)|난각번호\s*\d|냉장\s*두부|\d+\s*(?:일|시간)\s*이상")
ABSENT = re.compile(r"재고(?:가|는)?\s*(?:(?:현재|지금)\s*)?(?:없|0개)|재고.{0,14}확인되지\s*않|판매\s*가능(?:한)?\s*(?:실물|상품).{0,12}없|실물을\s*확인하지\s*못|요청하신\s*규격.{0,14}없|(?:낱병|작은\s*포장)[^.!?]{0,20}없")
REJECTED = re.compile(r"사지\s*않|안\s*사(?:겠|요|고)|안\s*살|패스할|보류할|필요\s*없|원하지\s*않")
NOT_EVIDENCE = re.compile(r"결제서만|서명.{0,14}(?:불일치|거절|실패)|(?:JWT|결제서).{0,15}(?:오류|유효하지)|네트워크|인증\s*오류|요청하신 상품은 현재 품절이거나")
TEST_BUYER = re.compile(r"^(?:테스트|검증|손님-체험|test|fixture|probe|owner|사장님)", re.I)
PARTICLE = r"(?=$|[^가-힣A-Za-z]|(?:이(?:나|랑|고|면|고요)?|가|은|는|도|만|을|를|하고|랑|및|나|와|과)(?=$|[^가-힣A-Za-z]))"
LABELS = ("sold_out","not_stocked","condition_unmet","market_unhandled")


def read(path, default=None):
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError):
        return default


def fold(text):
    return re.sub(r"[^0-9가-힣a-z]", "", unicodedata.normalize("NFKC", str(text)).casefold())


def literal(text):
    return r"\s*".join(re.escape(w) for w in text.split())


class Items:
    def __init__(self, config, atlas, rows):
        known = {term: family for family, aliases in FAMILIES.items() for term in aliases.split("|")}
        seed_folds = {fold(term):family for term,family in known.items()}
        seed_patterns = self.compile(known)
        self.catalog = set()
        self.skus = {}
        self.names = {}
        rules = config.get("overrides", {})
        all_rows = {r["sku"]: r for r in atlas if isinstance(r.get("sku"), str)}
        for r in rows:
            if r.get("sku"):
                all_rows[r["sku"]] = {**all_rows.get(r["sku"], {}), **r}
        for sku, item in all_rows.items():
            name = str(item.get("name", ""))
            override = rules.get(sku, {})
            atlas_terms = [name, item.get("standard_item", ""), *item.get("search_keywords", ()), *override.get("aliases", ())]
            family = next((seed_folds[fold(s)] for s in atlas_terms if fold(s) in seed_folds), None)
            if not family:
                candidate = self.find(name, seed_patterns)
                family = candidate[0] if candidate else SURFACE.get(item.get("group"))
            if not family:
                continue
            self.catalog.add(family)
            self.skus[sku] = family
            self.names[sku] = name
            for a in override.get("aliases", ()):
                if isinstance(a, str) and 2 <= len(fold(a)) <= 24:
                    known.setdefault(a, family)
        self.patterns = self.compile(known)

    @staticmethod
    def compile(known):
        return [(re.compile(r"(?<![가-힣A-Za-z])" + literal(x) + PARTICLE, re.I), family)
                for x,family in sorted(known.items(), key=lambda v: (-len(fold(v[0])), v[0]))]

    @staticmethod
    def find(text, patterns):
        chosen = []
        for pat, family in patterns:
            for m in pat.finditer(str(text)):
                if any(m.start()<b and a<m.end() for a,b,_ in chosen):
                    continue
                chosen.append((m.start(),m.end(),family))
        return list(dict.fromkeys(v for _,_,v in sorted(chosen)))

    def families(self,text):
        return self.find(text,self.patterns)


def inputs(project):
    root=project/"data/catalog-map"
    pointer=read(root/"latest.json",{})
    run=pointer.get("run","")
    if not re.fullmatch(r"runs/\d{8}T\d{6}\.\d{6}Z",run):
        raise ValueError("catalog atlas unavailable")
    atlas=read(root/run/"catalog_map.json")
    cfg=read(project/"app/market-control/shop_category_map.json")
    if not isinstance(atlas,list) or not atlas or not isinstance(cfg,dict):
        raise ValueError("catalog inputs unavailable")
    catalog=read(project/"app/market-control/shop_catalog.json",{})
    return Items(cfg,atlas,catalog.get("rows",[]))


def request_items(text,items):
    if not ASK.search(text):
        return set()
    out=set()
    for part in re.split(r"[.!?;\n](?!\d)|[,，](?!\d)",text):
        part=part.strip()
        if not part:
            continue
        match=NEG.match(part)
        if match:
            part=part[match.end():]
        if REJECTED.search(part) and not re.search(r"있나|있습|있으면|확인\s*해|알려|재고",part):
            continue
        # “연두부 말고” should not erase a separate request for ordinary tofu.
        part=re.sub(r"[가-힣]{2,14}\s*(?:은|는|을|를)?\s*(?:말고|제외|빼고)","",part)
        out.update(items.families(part))
    return out


def positives(reply,items):
    """Explicit live SKU options only; placeholders or price promises are not stock."""
    out=set()
    for line in reply.splitlines():
        if not re.search(r"(?<![a-zA-Z])[ABC]\s*등급",line) or not re.search(r"\d[\d,]*\s*(?:원|크레딧)",line):
            continue
        if not re.search(r"^\s*(?:[•*–-]|[0-9]+\.)|실물\s+\d+개|재고.{0,18}있|개당\s*\d[\d,]*\s*(?:원|크레딧)|있습니다\s*:",line):
            continue
        if re.search(r"대안|조건(?:과|이)\s*다|요청과\s*다|확인\s*불가|규격\s*불일치",line):
            continue
        out.update(items.families(line.split("등급",1)[0]))
    return out


def status(line):
    if NOT_EVIDENCE.search(line):
        return None
    if NON.search(line):
        return "market_unhandled"
    if SOLD.search(line):
        return "sold_out"
    if ABSENT.search(line):
        return "condition_unmet" if CONDITION.search(line) else "not_stocked"
    return None


def misses(text,reply,asked,items,fulfilled):
    out={}
    pos=positives(reply,items)
    last=set()
    for raw in reply.splitlines():
        if raw.lstrip().startswith(("•","*","-")):
            continue
        for line in re.split(r"(?<=[.!?])\s+",raw):
            line=line.strip()
            previous=last
            mentioned=set(items.families(line))&asked
            if mentioned:
                last=mentioned
            state=status(line)
            if not state:
                continue
            label,sep,detail=line.partition(":")
            if sep and len(label)<=56:
                state=status(detail) or state
                found=set(items.families(label))
                if label.strip() in GROUP_MATCH and not found&asked:
                    found=GROUP_MATCH[label.strip()]
            else:
                match=(NON if state=="market_unhandled" else SOLD if state=="sold_out" else ABSENT).search(line)
                if not match:
                    continue
                phrase=line[:match.start()]
                found=set(items.families(phrase))
                if not found:
                    # "현재 ... 재고에는 세탁세제와 ... 없어" and generic singular replies.
                    found=set(items.families(line))
                if not found and len(asked)==1 and GENERIC.search(line):
                    found=asked.copy()
                if not found and state=="condition_unmet" and len(previous)==1 and re.search(r"낱병|작은\s*포장",line):
                    found=previous.copy()
            for family in found&asked:
                if family==fulfilled:
                    continue
                if family=="커피" and re.search(r"믹스|인스턴트|봉지",text) and re.fullmatch(r"\s*코나\s*",label):
                    continue  # reporting Kona stock does not answer an instant coffee request
                # Catalog-aware precision guards: prevent non-catalog specs & pet treats from inflating not_stocked
                eff_state = state
                if family == "간식·과자":
                    if re.search(r"사료.{0,8}간식|배변패드|반려.{0,8}간식|강아지.{0,8}간식|고양이.{0,8}간식", text):
                        continue
                    if re.search(r"간식으로\s*먹을\s*(?:요거트|과일|빵|우유|두유)", text):
                        continue
                    if re.search(r"영유아\s*간식|아기\s*간식|이유식", text):
                        eff_state = "market_unhandled"
                    elif eff_state == "not_stocked" and re.search(r"[1-5]\s*천\s*원\s*(?:이하|안팎|미만)|소포장\s*과자|소량.{0,8}과자", text + " " + line):
                        eff_state = "condition_unmet"
                elif family == "두부":
                    if re.search(r"(?:냉장|찌개용|부침용|일반)\s*(?:보관\s*)?(?:부침[·,]?\s*)?(?:찌개용\s*)?두부", text + " " + line) and not re.search(r"연두부|실큰두부|순두부", text):
                        eff_state = "market_unhandled"
                elif family in ("우유", "두유"):
                    if eff_state == "not_stocked" and re.search(r"(?:낱개|1~2\s*팩|한두\s*팩|한\s*팩|소량\s*포장|소포장).{0,12}(?:우유|두유)|(?:우유|두유).{0,12}(?:낱개|1~2\s*팩|한두\s*팩|한\s*팩|소량)", text + " " + line):
                        eff_state = "condition_unmet"
                if eff_state=="not_stocked" and family not in items.catalog:
                    continue  # an unverified absence is not evidence of market unavailability
                if family in pos and eff_state in ("sold_out","not_stocked"):
                    # Keep explicitly unmet requested configurations even when an alternate size is listed.
                    if CONDITION.search(line) or re.search(r"냉장|낱개|소포장|\d+\s*(?:구|팩|kg|g|개)",line):
                        out[family]=("condition_unmet",line)
                    continue
                out[family]=(eff_state,line)
    return out


def calculate(project, now):
    items=inputs(project)
    entries=defaultdict(dict)
    total=0
    examples=defaultdict(list)
    log=project/"logs/talk.jsonl"
    with log.open(encoding="utf-8",errors="replace") as stream:
        for line_no,raw in enumerate(stream,1):
            try:
                row=json.loads(raw)
                ts=float(row["ts"])
            except (ValueError,TypeError,KeyError):
                continue
            if not now-86400<=ts<=now:
                continue
            total+=1
            buyer=str(row.get("from") or "").strip().casefold()
            text=row.get("text")
            reply=row.get("reply")
            if not buyer or TEST_BUYER.search(buyer) or not isinstance(text,str) or not isinstance(reply,str):
                continue
            asked=request_items(text,items)
            if not asked:
                continue
            checkout=row.get("checkout")
            fulfilled=items.skus.get(checkout.get("sku")) if isinstance(checkout,dict) else None
            found=misses(text,reply,asked,items,fulfilled)
            for family,(state,clause) in found.items():
                key=(buyer,family)
                old=entries[family].get(key)
                # A visitor contributes at most one count per family. Latest
                # documented classification wins if their constraints changed.
                if old is None or (ts,line_no)>old[:2]:
                    entries[family][key]=(ts,line_no,state)
                if len(examples[family])<3 and not any(x["buyer"]==buyer for x in examples[family]):
                    examples[family].append(dict(line=line_no,buyer=buyer,state=state,request=text,reply=clause))
    output=[]
    for family,people in entries.items():
        counts=Counter(s for _,_,s in people.values())
        output.append(dict(item=family,count=len(people),**{s:counts[s] for s in LABELS}))
    output.sort(key=lambda r:(-r["count"],r["item"]))
    assert all(r["count"]==sum(r[s] for s in LABELS) for r in output)
    return dict(schema=1,generated_at=int(now),window_hours=24,scanned_turns=total,
                foods=[r for r in output if r["item"] not in GOODS],
                goods=[r for r in output if r["item"] in GOODS]),examples


def publish(path,doc):
    fd,tmp=tempfile.mkstemp(prefix=".missed-demand-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as f:
            json.dump(doc,f,ensure_ascii=False,separators=(",",":"))
            f.write("\n")
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--project",type=Path,required=True)
    ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--as-of",type=int)
    args=ap.parse_args()
    doc,_=calculate(args.project,args.as_of or int(time.time()))
    publish(args.output,doc)


if __name__=="__main__":
    main()
