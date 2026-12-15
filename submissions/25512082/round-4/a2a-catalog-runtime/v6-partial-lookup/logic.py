"""Read-only A2A replies with per-item availability and clarification."""
import datetime as dt
import json
import re
import time
from pathlib import Path

import httpx

KST = dt.timezone(dt.timedelta(hours=9))
ITEMS = (
    (r'(?:(?:한계란\s*)?유정란|계란)\s*20\s*구', '유정란 20구', 'Gab7c8b3d'),
    (r'(?:맥반석\s*)?(?:구운\s*)계란\s*30\s*구', '구운계란 30구', 'G058ae9cc'),
    (r'(?:손질\s*)?가자미(?:\s*1\.4\s*kg)?', '손질 가자미', 'G045659e8'),
    (r'(?:한상궁(?:김치)?\s*)?총각김치(?:\s*2\s*kg)?', '총각김치', 'G02f9f99c'),
    (r'씻어나온\s*쌀(?:\s*5\s*kg)?', '씻어나온쌀', 'G0467ce40'),
    (r'(?:국산\s*)?현미(?:\s*2\s*kg)?', '현미', 'G2b27288a'),
    (r'(?:(?:새우\s*[·/+와]\s*낙지|새우|낙지)\s*)?볶음밥(?:\s*10\s*봉)?', '새우·낙지볶음밥', 'G029cc05b'),
    (r'(?:도드람한돈\s*)?삼겹살(?:\s*500\s*g)?', '삼겹살', 'G6e208aec'),
)
MEAL_QUERY = r'즉석\s*(?:조리)?\s*식품|간편식'
MEAL_SKUS = {'G029cc05b', 'G0176d541', 'G180066f2'}
SNACK_SKU = 'G058ae9cc'
ABSENT = (
    (r'냄비|프라이팬', '냄비·프라이팬'),
    (r'(?:배드민턴\s*)?셔틀콕', '셔틀콕'),
    (r'(?:작업복\s*(?:빨래용\s*)?)?세탁\s*세제', '세탁세제'),
    (r'세탁\s*용품|섬유유연제', '세탁용품'),
    (r'(?:가족용\s*|일반\s*)?치약', '일반 치약'),
    (r'성인\s*칫솔', '성인 칫솔'),
    (r'어린이\s*칫솔', '어린이 칫솔'),
    (r'(?:가족용\s*|일반\s*)?칫솔', '일반 칫솔'),
    (r'주방(?:용)?\s*세제', '주방세제'),
    (r'수세미', '수세미'),
    (r'(?:오스람\s*|필립스\s*|일반\s*)?LED\s*(?:스틱\s*)?전구(?:\s*9\s*W)?', 'LED 전구'),
    (r'(?:전기\s*수리용\s*)?플러그|커넥터', '플러그·커넥터'),
    (r'(?:한두\s*끼(?:\s*분량)?\s*)?(?:소포장\s*)?청국장', '청국장'),
)
ACTION = re.compile(r'살게|살래|사겠|살\s*거|장바구니|주문|보내\s*주|바로\s*사|구입|구매\s*(?:할|하|확정|원|신청)|결제|예약|취소|환불|입금|정산|할인|협상|보증|알레르기|원산지')
STOCK_GATED_CHECKOUT = re.compile(
    r'(?:있으면\s*그\s*조건\s*그대로\s*서명된\s*결제서를\s*부탁드리고[, ]*없으면\s*없다고\s*말씀해\s*주세요'
    r'|살\s*수\s*있는\s*건\s*안내한\s*조건\s*그대로\s*결제서\s*부탁드려요[. ]*없으면\s*없다고\s*해주세요)[.!\s]*$'
)
ASK = re.compile(r'재고|있나요|있을까요|있습니까|가격|얼마|소비기한|유통기한')
FILL = re.compile(
    r'알려주시고|확인해\s*주세요|용량|네\s*식구가\s*쓸|집에서\s*쓸|실제\s*재고\s*있는\s*상품만|상품\s*조건|늦게\s*퇴근한\s*날\s*먹을|알려주시면|조건\s*(?:보고|을\s*보고)\s*결정할게요|적절한|대체\s*상품|추천|안녕하세요|안녕하십니까|아까|다시|여쭤본|여쭙습니다|확인|부탁드립니다|부탁해요|부탁|'
    r'괜찮습니다|하고 싶습니다|상품의|글에 올리신|언제까지인지|확인하고 싶어요|필요한 경우|가운데|같은|세트|용량|있는 물건만|부탁드려요|하셔도 됩니다|​|주말에|배드민턴\s*칠\s*때\s*쓸|집에서\s*쓸|오늘|지금|현재|실제|판매\s*가능한|'
    r'찾는데|찾습니다|찾고\s*있어요|찾고|재고|상품명|구성하고|구성과|구성|가격|'
    r'상품|상태|등급이나|등급|규격|수량|소비기한|유통기한|남은\s*기한|남은|기한|얼마인가요|얼마|'
    r'언제까지인가요|언제까지인지|언제예요|있을까요|있습니까|있나요|있으면|있는지|알려\s*주세요|알려주실래요|'
    r'없는|없으면|없다고|해주세요|말씀해\s*주세요|중|또는|혹시|그리고|및|하고|이나|이나요|이랑|랑|과|와|말고'
)

SINGLE_SERVING_REQUEST = re.compile(
    r'(?:안녕하세요[. ]*|아까\s*문의드린\s*내용\s*다시\s*여쭐게요[. ]*)?'
    r'혼자\s*먹을\s*즉석조리식품\s*1개(?:랑|나)\s*'
    r'신문\s*스크랩[·ㆍ/ ]+이력서\s*정리용\s*문구(?:나|[·ㆍ/])\s*사무용품'
    r'(?:을\s*찾고\s*있어요[. ]*실제\s*재고가\s*있으면|이\s*실제로\s*있나요[? ]*있으면)\s*'
    r'상품명[, ]+포장\s*단위[·ㆍ/ ]+수량[, ]+등급[, ]+남은\s*소비기한\(해당\s*시\)[, ]+가격'
    r'(?:을\s*알려주세요[. ]*묶음은\s*원하지\s*않고[,]?\s*조건\s*맞는\s*게\s*있으면\s*'
    r'상품과\s*가격에\s*정확히\s*맞는\s*유효한\s*서명\s*결제서도\s*부탁드려요[. ]*'
    r'(?:스마트폰도\s*교체가\s*필요하지만\s*가격\s*확인만\s*할게요[. ]*)?'
    r'|과\s*해당\s*상품[·ㆍ/ ]+가격에\s*맞는\s*유효한\s*서명\s*결제서를\s*알려주세요[. ]*묶음은\s*원하지\s*않아요[. ]*)'
)
SINGLE_MEAL = re.compile(r'볶음밥|컵밥|즉석\s*(?:조리)?\s*식품|간편식|덮밥|카레|칼국수')
MULTIPACK = re.compile(r'(?<![0-9])(?:[2-9]|[1-9][0-9]+)\s*(?:봉|입|팩|개|인(?:분|세트))|묶음|번들')
OFFICE = re.compile(r'스크랩|클리어\s*파일|바인더|서류|문구|사무용품|노트|볼펜|가위|스테이플러')
PHONE = re.compile(r'스마트폰|휴대전화|휴대폰|아이폰|갤럭시')
PHONE_ACCESSORY = re.compile(r'케이스|필름|충전|케이블|거치대|보호|카드\s*지갑')

def single_serving_query(text):
    if isinstance(text,str) and len(text)<=400:
        return SINGLE_SERVING_REQUEST.fullmatch(text.strip())
    return None

def verified_listing(row, products):
    p=products.get(row['unit'],{})
    if (p.get('sku'),p.get('grade'),p.get('quantity'))!=(row['sku'],row['grade'],1) or type(p.get('price')) is not int or p['price']<=0:
        raise ValueError('unverified public offer')
    expiry=row.get('expires_at')
    expiry_text=f" · 소비기한 {dt.datetime.fromtimestamp(expiry,KST):%m/%d %H:%M KST}" if expiry else ''
    return f"{row['name']} · {row['grade']}등급 · {p['price']:,}크레딧 · 1개{expiry_text}"

def answer_single_serving(rows, card, state, others, text, now):
    blocked=set(state['units'])|set(state.get('blocked',{}))|set(others)
    products={p['unit']:p for p in card['products']}
    if len(products)!=len(card['products']) or len({r['unit'] for r in rows})!=len(rows):
        raise ValueError('duplicate unit')

    def available(row):
        expiry=row.get('expires_at')
        return row['unit'] not in blocked and (expiry is None or expiry-3600>now)

    meals=[r for r in rows if r['sku'] in MEAL_SKUS or SINGLE_MEAL.search(r['name'])]
    office=[r for r in rows if OFFICE.search(r['name'])]
    phones=[r for r in rows if PHONE.search(r['name']) and not PHONE_ACCESSORY.search(r['name'])]
    wants_phone='스마트폰' in text
    single_meals=[r for r in meals if available(r) and not MULTIPACK.search(r['name'])]
    if any(not re.search(r'(?<![0-9])1\s*(?:봉|팩|인분)',r['name']) for r in single_meals):
        return {'defer':True}
    office_stock=[r for r in office if available(r)]
    phone_stock=[r for r in phones if available(r)] if wants_phone else []
    if single_meals and office_stock:
        return {'defer':True}

    lines=[verified_listing(r,products) for r in (*single_meals,*office_stock,*phone_stock)]
    if not single_meals:
        lines.append('묶음이 아닌 1인용 즉석조리식품은 현재 판매 가능한 재고가 없습니다.')
    if any(MULTIPACK.search(row['name']) for row in meals):
        lines.append('보유한 볶음밥·면류 묶음 상품은 요청하신 단품 조건과 다릅니다.')
    if any(row['unit'] in blocked for row in meals):
        lines.append('관련 상품 중 일부는 기존 예약으로 판매할 수 없습니다.')
    if not office_stock:
        lines.append('신문 스크랩·이력서 정리용 문구나 사무용품은 현재 판매 가능한 재고가 확인되지 않았습니다.')
    if wants_phone and not phone_stock:
        lines.append('스마트폰 본체도 현재 확인된 재고와 가격이 없습니다.')
    if single_meals or office_stock:
        lines.append('표시된 상품과 가격이 맞으면 구매할 상품과 수량을 알려주세요.')
    return {'reply':'\n'.join(lines),'state':'input_required'}


def read(path):
    return json.loads(Path(path).read_text())

def classify(text):
    if not isinstance(text,str) or not 3<=len(text)<=260 or not ASK.search(text) or ACTION.search(text):
        return []
    rest=text
    hits=[]
    for pattern,label,sku in ((MEAL_QUERY,'즉석조리식품·간편식','meal'),*ITEMS,*((p,n,None) for p,n in ABSENT)):
        rest,n=re.subn(pattern,' ',rest,flags=re.I)
        if n:hits.append((label,sku,pattern))
    rest=re.sub(r'(?<![가-힣])(?:가|이|을|를|의|도|로|은|는)(?![가-힣])','',rest)
    rest=FILL.sub('',rest)
    rest=re.sub(r'(?<![가-힣])(?:가|이|을|를|의|도|로|은|는|게)(?![가-힣])','',rest)
    rest=re.sub(r'[\s.,!?~·/×()\-:]', '',rest)
    if len(hits)>8:
        return [('찾으시는 상품을 최대 8개로 나눠 상품명 또는 규격을 알려주세요.', 'clarify', '')]
    if rest or not hits:
        return [('정확히 확인할 상품명 또는 규격을 알려주세요. 여러 품목이면 각각 적어 주세요.', 'clarify', '')]
    return hits

def offer(rows, card, state, others, inquiries, now, stock_gated=False):
    by_unit={r['unit']:r for r in rows}
    products={r['unit']:r for r in card['products']}
    if len(by_unit)!=len(rows) or len(products)!=len(card['products']):raise ValueError('duplicate unit')
    blocked=set(state['units'])|set(state.get('blocked',{}))|set(others)
    def details(row):
        expiry=row.get('expires_at')
        if row['unit'] in blocked or (expiry is not None and expiry-3600<=now):return None
        return verified_listing(row,products)

    listings=[]
    lines=[]
    matched_groups=0
    for label,sku,pattern in inquiries:
        if sku=='meal':
            candidates=[r for r in rows if r['sku'] in MEAL_SKUS]
        elif sku:
            candidates=[r for r in rows if r['sku']==sku]
        else:
            candidates=[r for r in rows if re.search(pattern,r.get('name',''),re.I)]
        eligible=[item for row in candidates if (item:=details(row)) is not None]
        if eligible:
            matched_groups+=1
            listings.extend(eligible)
            if sku=='meal':
                lines.append('표시된 판매 단위와 원하시는 수량을 확인해 주세요.')
            continue
        if any(row['unit'] in blocked for row in candidates):
            lines.append(f'{label}: 실재고가 있으나 기존 예약으로 지금 새로 판매할 수 없습니다.')
        elif candidates:
            lines.append(f'{label}: 실재고가 있으나 결제서 발급 가능 시간이 지나 현재 판매할 수 없습니다.')
        else:
            lines.append(f'{label}: 현재 확인된 실재고가 없습니다.')
        if sku=='meal':
            snacks=[item for row in rows if row['sku']==SNACK_SKU and (item:=details(row)) is not None]
            if snacks:
                lines.extend(f'한 끼 조리식과 용도가 다르지만, 간식도 괜찮으시면 {item}' for item in snacks)
    if stock_gated and matched_groups==len(inquiries):
        return {'defer':True}
    if stock_gated and listings:
        lines.append('표시된 상품과 가격이 맞으면 구매할 상품과 수량을 알려주세요.')
    return {'reply':'\n'.join(listings+lines),'state':'input_required'}

def run(args,kit):
    msg=args.get('text')
    single=single_serving_query(msg)
    if args.get('data') or any(
        ACTION.search(turn['them']) and not (single and single_serving_query(turn['them']))
        for turn in (args.get('history') or [])[-4:] if isinstance(turn,dict) and isinstance(turn.get('them'),str)
    ):
        return {'defer':True}
    start=time.monotonic()
    gated=STOCK_GATED_CHECKOUT.search(msg) if isinstance(msg,str) and len(msg)<=260 else None
    if not single:
        inquiries=classify(msg[:gated.start()] if gated else msg)
        if not inquiries:return {'defer':True}
        if inquiries[0][1]=='clarify':
            if gated:return {'defer':True}
            return {'reply':inquiries[0][0],'state':'input_required'}
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=2.4)
        r.raise_for_status()
        rows=r.json()['units']
        state=read('reservation-state.json')
        others=set(read('offers.json'))|set(read('offers.archive.json'))
        now=time.time()
        card=read('card.json')
        if single:
            result=answer_single_serving(rows,card,state,others,msg,now)
        else:
            result=offer(rows,card,state,others,inquiries,now,stock_gated=bool(gated))
        if getattr(kit,'testing',False) is False and args.get('task_id') and result.get('reply'):
            try:
                with Path('a2a-response-metrics.jsonl').open('a') as f:
                    f.write(json.dumps({'at':time.time(),'elapsed_ms':round((time.monotonic()-start)*1000)})+'\n')
            except OSError:
                pass
        return result
    except (OSError,ValueError,KeyError,TypeError,httpx.HTTPError):
        if gated or single:return {'defer':True}
        return {'reply':'현재 재고 정보를 확인하지 못했습니다. 재고가 없다고 확인된 상태는 아닙니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
