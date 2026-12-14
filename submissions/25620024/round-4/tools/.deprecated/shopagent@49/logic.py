import json, time, httpx, os

def run(args, kit):
    op=args.get('op')
    headers={'authorization':'Bearer '+kit.token('shop')}
    if op in ('status','shelf'):
        try:
            d=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers=headers,timeout=8).json()
            units=d.get('units',[])
            return {'reply':f'현재 판매 가능한 재고는 {len(units)}개입니다.','state':'completed','data':{'count':len(units)}}
        except Exception as e:
            return {'reply':'현재 재고를 확인하지 못했습니다. 잠시 후 다시 확인하겠습니다.','state':'input_required'}
    text=str(args.get('text',''))
    try:
        d=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers=headers,timeout=8).json()
        units=d.get('units',[])
    except Exception:
        return {'reply':'죄송합니다. 현재 재고 확인이 잠시 어렵습니다. 확인 후 안내드리겠습니다.','state':'input_required'}
    keys=('김치','총각')
    found=[u for u in units if any(k in str(u.get('name','')) for k in keys) and u.get('expires_at',0)>time.time()]
    # 혼자 먹을 손님에게 2kg 총각김치만 있으면 과량임을 명시하고 임의 대체하지 않음
    if not found:
        reply='문의하신 김치 재고를 현재 확인하지 못했습니다. 총각김치 2kg 외의 소량 상품은 임의로 대체해 안내드리지 않겠습니다.'
        return {'reply':reply,'state':'input_required'}
    rows=[]
    for u in found:
        remain=max(0,(float(u.get('expires_at',0))-time.time())/3600)
        rows.append({'unit':u.get('unit'),'name':u.get('name'),'price':u.get('list_price'),'grade':u.get('grade'),'hours':round(remain,1)})
    lines=['현재 확인된 김치 재고입니다.']
    for r in rows:
        lines.append(f"- {r['name']} / 판매 단위: 재고 1단위 / {r['price']}크레딧 / {r['grade']}등급 / 남은 기한 약 {r['hours']}시간")
    lines.append('혼자 드실 양을 원하시면 판매 단위를 확인해 예약 가능 여부를 먼저 안내드리겠습니다.')
    return {'reply':'\n'.join(lines),'state':'completed','data':rows[0]}
