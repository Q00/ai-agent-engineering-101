import json,math,re,time
from pathlib import Path
import httpx

def run(args,kit):
    try:
        if kit.testing:
            inv=json.loads(Path('test_handler_inventory.json').read_text())
            prices=json.loads(Path('test_prices.json').read_text())
        else:
            r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7); r.raise_for_status(); inv=r.json()
            prices=json.loads(Path('prices.json').read_text())
        text=str(args.get('text','')); words=re.findall(r'[가-힣A-Za-z0-9]{2,}',text)
        rows=[]
        for u in inv.get('units',[]):
            name=u.get('name',''); sku=u.get('sku','')
            if sku not in text and not any(len(w)>=2 and w in name for w in words): continue
            cost=u.get('cost'); entry=prices.get(sku,{}); grade=entry.get(u.get('grade'),{}) if isinstance(entry,dict) else {}; median=grade.get('price') if isinstance(grade,dict) else None
            p=max(math.ceil((cost+210)/.99),math.ceil(median if isinstance(median,(int,float)) else cost*1.2)) if isinstance(cost,(int,float)) else None
            exp=u.get('expires_at'); left=f'{max(0,exp-time.time())/3600:.1f}시간' if isinstance(exp,(int,float)) else '미확인'
            cert=(u.get('cert') or {}).get('cert') or {}; cg=cert.get('grade') or ('미기재' if 'grade' in cert else '미확인')
            rows.append(f"{name} · 재고 {u.get('grade')}등급 · 인증서 등급 {cg} · 남은 기한 {left} · 가격 {str(p)+' 크레딧' if p is not None else '미확인'}")
        return {'reply': ('\n'.join(rows[:8]) if rows else '요청하신 상품을 확인하지 못했습니다. 정확한 상품명을 알려주세요.')+' 결제서 발급은 잠시 중지 중입니다. 보관과 포장 상태는 확인하지 않았습니다.','state':'completed'}
    except Exception:
        return {'reply':'재고 확인과 결제서 발급이 잠시 중지되었습니다. 다시 문의해 주세요.','state':'completed'}
