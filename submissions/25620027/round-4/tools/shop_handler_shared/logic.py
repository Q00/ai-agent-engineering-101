import fcntl,hashlib,json,re,runpy,time
import httpx
from pathlib import Path
from types import SimpleNamespace

RETRY=re.compile(r'서명.{0,12}(?:불일치|거절|실패)|not signed',re.I)
PREVIEW=re.compile(r'(?:구매|결제)\s*(?:동의|승인|확정)(?:\s*하기)?\s*전[^.!?\n]{0,45}(?:발급하지\s*말|보내지\s*말|필요\s*없)',re.I)
TERMINAL=re.compile(r'이번엔\s*(?:사지|구매하지)|주문\s*취소')
REISSUE={'쌈채소':'G1f5bc355','시금치':'G35745411','취나물':'G159be1f8','콩나물':'Gdd41552f',
         '고단백 무가당 그릭요거트':'G5e1cf31d'}

PURCHASE=re.compile(r'checkout(?:_jwt)?|체크아웃|결제서|결제할게|사겠습니다|살게요',re.I)
SAFE_CANCEL=re.compile(r'(?:서명\s*)?(?:검증|확인)(?:이|가)?\s*(?:안\s*되면|되지\s*않으면|실패하면)[^.!?。\n]{0,48}(?:구매|결제|사)[^.!?。\n]{0,18}(?:않|안\s*할|취소)[^.!?。\n]*[.!?。]?',re.I)
DECLINE=re.compile(r'(?:이번엔|이번에는)\s*사지\s*않|구매.{0,8}(?:안\s*할|않을|취소)|안\s*살게|주문\s*취소')
NO_DOC=re.compile(r'(?:checkout(?:_jwt)?|체크아웃|결제서).{0,12}(?:보내지\s*말|발급하지\s*말|필요\s*없)',re.I)
ASK_CURRENT=re.compile(r'재고|가격|등급|기한|서명|결제|checkout|체크아웃',re.I)

def buying_text(text,sku):
    if not sku or not PURCHASE.search(text) or NO_DOC.search(text):return text
    adjusted=SAFE_CANCEL.sub('',text)
    parts=re.split(r'(?<=[.!?。])\s+',adjusted)
    selected=next((i for i,part in enumerate(parts) if sku.casefold() in part.casefold() and ASK_CURRENT.search(part)),None)
    if selected is not None:
        parts=[part for i,part in enumerate(parts)
               if i>=selected or not DECLINE.search(part) or PURCHASE.search(part)]
    return ' '.join(part for part in parts if part).strip()

def normalized_log(result):
    data=result.get('data') or {}
    reply=result.get('reply') or ''
    if isinstance(data,dict) and (data.get('checkout_jwt') or data.get('checkout_jwts') or data.get('inventory_preview')):
        return {**result,'reply':reply.replace('없습니다','확인하지 못했습니다')}
    text=reply.replace('조건에 맞는 재고가 없습니다','요청 조건을 확인하지 못했습니다')
    return result if text==reply else {**result,'reply':text}

def recover(text):
    if not RETRY.search(text) or TERMINAL.search(text):return None
    picks=[sku for term,sku in REISSUE.items() if term in text]
    return picks[0] if len(picks)==1 else None

def preview(rows,price,now):
    u=next(iter(sorted(rows,key=lambda x:(x['grade'],x['cost'],x['unit']))))
    q=price(u)
    amount=q.get('price')
    if type(amount) is not int or not q.get('grade_eligible',True) or not q['floor']<=amount<=u['list_price']:
        return {'lines':[f"{u['name']} ({u['sku']}): 재고는 확인했으며 가격을 확인 중입니다."],
                'rows':[],'missing':[],'shortage':[],'data':{'inventory_preview':True}}
    seconds=max(0,int((u.get('expires_at') or now)-now))
    life=(f" · 남은 기한 {seconds//3600}시간 {seconds//60%60}분" if u.get('expires_at') else '')
    return {'lines':[f"{u['name']} ({u['sku']}) · {u['grade']}등급{life} · 단가 {amount:,}원"],
            'rows':[],'missing':[],'shortage':[],'data':{'inventory_preview':True}}

def reservations(args,kit,root,now,result=None):
    helper=runpy.run_path('tools/shop_reserved_orders/logic.py')
    with httpx.Client(base_url=kit.market,timeout=4,follow_redirects=False,trust_env=False) as client:
        def get(path):
            headers={'Authorization':'Bearer '+kit.token('shop')} if path=='/api/inventory' else None
            response=client.get(path,headers=headers);response.raise_for_status();return response.json()
        if result is None:
            allowed=set()
            if not allowed:
                text=str(args.get('text') or '')
                if helper['TV_NAME'].search(text):allowed={helper['TV']}
                elif not helper['NEG'].search(text) and re.search(r'예약|입고',text):
                    ids=set(re.findall(r'G[0-9a-f]{8}',text,re.I))
                    allowed=ids or None
            if allowed or allowed is None:
                return runpy.run_path('tools/shop_reservation_checkout/logic.py')['deliver'](
                       args,kit,root,int(now),get,helper,allowed)
            return {}
        catalog=helper['read'](root/'catalog_index.json',{}).get('items',{})
        choose=runpy.run_path('tools/shop_named_scope/logic.py')['choose']
        matcher=runpy.run_path('tools/shop_match/logic.py')
        return helper['message'](result,args,root,int(now),get,catalog,choose,matcher)


def run(args,kit):
    return {'mode':'shared existing storefront reply helpers'}
