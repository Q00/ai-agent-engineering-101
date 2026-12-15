import httpx

def run(args,kit):
    r=httpx.get(kit.market+'/api/restock',timeout=10); r.raise_for_status(); w=r.json()
    return {'open':w['open'],'opens_at':w['opens_at'],'next_action':'restock' if w['open'] else 'sales_check -> price_tool -> forum_post -> write_card if stock changed','warning':'도구 간 호출 인터페이스가 없어 순찰 단계는 직접 실행해야 합니다.'}
