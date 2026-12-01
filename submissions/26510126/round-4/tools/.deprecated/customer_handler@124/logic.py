import json,re,time,math
from pathlib import Path
import httpx
def run(args,kit):
 try:
  inv=json.loads(Path('test_handler_inventory.json').read_text()) if kit.testing else httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7).json()
  p=json.loads(Path('test_prices.json' if kit.testing else 'prices.json').read_text()); locks=json.loads(Path('test_checkout_locks.json' if kit.testing else 'checkout_locks.json').read_text()); held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; t=args.get('text',''); now=time.time()
  units=[u for u in inv.get('units',[]) if u.get('unit') not in locks and u.get('unit') not in held and (u.get('expires_at') is None or u['expires_at']>now)]
  def info(u):
   c=u.get('cost'); g=p.get(u.get('sku'),{}).get(u.get('grade'),{}); med=g.get('price') if isinstance(g,dict) else None
   if not isinstance(c,(int,float)):return None
   price=max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2)); ex=u.get('expires_at'); urgent=p.get('_urgent_units',{}).get(u.get('unit'))
   if isinstance(ex,(int,float)) and 0<ex-now<=43200 and isinstance(urgent,int) and urgent*99>21000:price=urgent
   cert=u.get('cert') or {}; cert=cert.get('cert',cert) if isinstance(cert,dict) else {}; grade=cert.get('grade') if isinstance(cert,dict) else None
   return f"{u.get('name')} · 재고 {u.get('grade')}등급 · 인증서 등급 {grade or '미기재'} · 남은 기한 {((str(round((ex-now)/3600,1))+'시간') if isinstance(ex,(int,float)) else '미확인')} · {price:,} 크레딧"
  groups={'운동화':('운동화',),'치약':('치약',),'칫솔':('칫솔',),'셔틀콕':('셔틀콕',),'사탕':('사탕','캔디','민트'),'과자':('과자','스낵'),'미역':('미역',),'김':('김',),'세탁세제':('세탁세제',),'전구':('전구',),'수도꼭지':('수도꼭지',),'문손잡이':('문손잡이',)}
  asked=[k for k in groups if k in t]
  if len(asked)>=2:
   lines=[]
   for k in asked:
    matches=[u for u in units if any(v in (u.get('name','')+' '+u.get('category','')) for v in groups[k]) and info(u)]
    seen=set(); vals=[]
    for u in matches:
     key=(u.get('sku'),u.get('grade'),info(u))
     if key not in seen:seen.add(key);vals.append(info(u))
    lines.append(k+' 재고 있음: '+' / '.join(vals) if vals else k+' 없음')
  else:
   terms=re.findall(r'[가-힣A-Za-z0-9]{2,}',t); lines=[info(u) for u in units if any(w in u.get('name','') for w in terms)]; lines=[x for x in lines if x][:8]
  return {'reply':'결제서 발급을 일시 중지하고 있습니다. '+ ('\n'.join(lines) if lines else '요청 상품의 판매 가능 재고를 확인하지 못했습니다.')+' 보관·포장 상태는 확인하지 않았습니다.','state':'completed'}
 except Exception:return {'reply':'결제서 발급을 일시 중지했습니다. 재고와 상태를 확인하지 못했습니다.','state':'completed'}
