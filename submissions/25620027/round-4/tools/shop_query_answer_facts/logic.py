import re
import runpy

GOODS_QUERIES=(
    ("새청무쌀",r"새청무(?:\s*쌀)?",r"새청무"),
    ("우유",r"(?<!두)우유(?!\s*(?:식빵|빵|쿠키|케이크))",r"우유|멸균유"),
    ("요거트",r"요거트|요구르트",r"요거트|요구르트"),
    ("주스",r"주스|쥬스",r"주스|쥬스"),
    ("코코아",r"코코아|핫초코",r"코코아|핫초코"),
    ("생수",r"생수|먹는\s*샘물",r"생수|샘물"),
    ("계란",r"계란|달걀|유정란",r"계란|달걀|유정란|등급란"),
    ("즉석조리식품",r"즉석\s*(?:조리\s*)?식품|즉석조리",r"즉석조리"),
    ("컴퓨터 본체",r"컴퓨터\s*본체|데스크톱",r"컴퓨터\s*본체|데스크톱"),
    ("돼지고기",r"돼지고기",r"돼지고기|삼겹살|목살"),
    ("김치",r"김치",r"김치"),
    ("세탁세제",r"세탁\s*세제",r"세탁\s*세제"),
    ("조리 오징어",r"조리\s*오징어",r"조리\s*오징어|오징어\s*볶음"),
    ("채소",r"신선\s*채소|제철\s*채소",r"채소|신선야채|쌈채소"),
    ("맥주",r"맥주(?!\s*효모)",r"맥주(?!\s*효모)"),
)
GROUP_ACK=re.compile(r"\s*(?:은|는|도|이|가|을|를)?\s*(?:말고|제외|필요\s*없|없는\s*건\s*알|없다고\s*하셨)")
DISPLAY_ASK=re.compile(r"재고|등급|가격|취급|비교|조건|판매")
NON_ORDER=re.compile(r"(?:결제서|체크아웃|checkout(?:_jwt)?)\s*(?:는|를|도)?\s*(?:지금은?\s*)?(?:보내|발급하|전달하)\s*지\s*(?:마|말|않아|않으셔도)",re.I)

CHECKOUT_DEFERRED = re.compile(
    r'\A(?![\s\S]*(?:checkout(?:_jwt)?|결제서).{0,25}(?:보내\s*주|보내\s*줘|주세|부탁|발급해))'
    r'[\s\S]*?(?:조건|정보|포장량|등급|기한)\s*(?:을\s*)?확인(?:한)?\s*(?:뒤|후)(?:에)?'
    r'.{0,16}(?:구매|결제)\s*여부'
)
INFORMATION_ONLY = re.compile(
    r'\A(?![\s\S]*(?:checkout(?:_jwt)?|결제서).{0,30}(?:보내|주세|부탁|발급))'
    r'(?![\s\S]*(?:사겠|살게|구매하겠|구매할게|결제하겠|결제할게|주문하겠|주문할게))'
    r'[\s\S]*?(?:가격|재고|포장량|보관방법)(?:이|가|도)?\s*궁금(?:합니다|해요)',re.I)
NON_ORDER = re.compile(rf'{NON_ORDER.pattern}|{CHECKOUT_DEFERRED.pattern}|{INFORMATION_ONLY.pattern}',re.I)

def explicit_products(text):
    return [(label,product) for label,query,product in GOODS_QUERIES
            if any(not GROUP_ACK.match(text[m.end():]) for m in re.finditer(query,text,re.I))]

def supplemental_groups(text,wanted,rows,groups,matcher):
    revised=dict(groups)
    for name,pattern in wanted:
        codes=sorted({unit['sku'] for unit in rows
                      if re.search(pattern,str(unit.get('name') or '')+' '+str(unit.get('category') or ''),re.I)
                      and (name not in ('우유','요거트') or not re.search(r'식빵|빵|베이커리|쿠키|치즈|버터|빙과',
                                   str(unit.get('name') or '')+' '+str(unit.get('category') or '')))
                      and (name!='김치' or str(unit.get('category') or '').split('>')[-1]=='김치')
                      and matcher.get('stock_name_fits',lambda *a:True)(unit,text)})
        groups_matching=[k for k in revised if k==name
                         or (name=='즉석조리식품' and k=='즉석조리')
                         or set(codes)&set(revised[k])]
        if not groups_matching:
            revised[name]=codes
    if CHECKOUT_DEFERRED.search(text):
        intent=runpy.run_path('tools/shop_checkout_intent_filter/logic.py')
        declined=intent['named_declines'](text,rows)
        revised={name:[sku for sku in skus if sku not in declined]
                 for name,skus in revised.items() if not skus or any(sku not in declined for sku in skus)}
    return revised

def availability_label(key,catalog,units):
    meta=catalog.get(key) or next((u for u in units if u.get('sku')==key),{})
    if isinstance(meta,dict) and meta.get('name'):
        return str(meta['name'])[:70]
    if re.fullmatch(r'G[0-9a-f]{8}',str(key),re.I):
        return str(key)
    return str(key).strip() or '요청하신 품목'

def preview_prices(get,items,live,policy,quote,bargain,now,text,catalog,holds,task):
    chain=get('/api/chain')
    fees={'now':now,'market_fee_bps':int(chain['market_fee_bps']),
          'network_fee_credits':(int(chain['network_fee_credits'])+1)//2}
    options=[]
    sale_scope=runpy.run_path('tools/shop_checkout_intent_filter/logic.py').get('unit_intent_ok',lambda *_:True)
    for key,skus in items:
        title=availability_label(key,catalog,live)
        low=[]
        for unit in live:
            if unit['sku'] not in skus or not sale_scope(unit,text,now) or not policy['allowed'](unit,{'text':text},now):continue
            if unit.get('grade')=='C' and re.search(r'A\s*(?:나|또는|·|/|및)\s*B\s*등급만',text,re.I):
                continue
            hold=holds.get(unit['unit'])
            if isinstance(hold,dict) and hold.get('task') not in (None,task) and hold.get('until',0)>now:continue
            result=policy['final_price'](unit,{'text':text},{},fees,quote,bargain,None,set())
            amount=result.get('price') if isinstance(result,dict) else None
            if type(amount) is int and amount>0 and result.get('grade_eligible',True):
                low.append((unit['grade'],amount,unit))
        if not low:
            options.append(f'{title}: 지금 판매 가능한 재고가 없습니다.')
            continue
        grade,amount,unit=min(low,key=lambda x:(x[0],x[1],x[2]['unit']))
        name=unit.get('name') or title
        life=(f" · 남은 기한 {int((unit['expires_at']-now)//3600)}시간"
              if unit.get('kind')=='food' and unit.get('expires_at',0)>now else '')
        prefix='대신 ' if key=='대신 가능한 생선' else ''
        options.append(f'{prefix}{name} · {grade}등급 · {amount:,}원{life}')
    return options

def run(args,kit):
    return {'mode':'catalogue response facts and quote-free preview'}
