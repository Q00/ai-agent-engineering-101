from datetime import datetime, timezone, timedelta
import httpx
KST=timezone(timedelta(hours=9))
def rows(raw,sku):
    return [{'unit':r.get('unit'),'grade':r.get('grade'),'expires_kst':datetime.fromtimestamp(float(r['expires_at']),KST).isoformat(timespec='seconds') if r.get('expires_at') is not None else None} for r in raw if str(r.get('sku','')).lower()==sku.lower()]
def run(args,kit):
    sku=str(args['sku']).strip()
    if not sku: raise ValueError('sku required')
    with httpx.Client(base_url=kit.market,timeout=9,headers={'Authorization':'Bearer '+kit.token('shop')}) as c:
        res=c.get('/api/shop/inventory/units');res.raise_for_status()
    body=res.json()
    raw=next((body[k] for k in ('items','units','goods') if isinstance(body.get(k),list)),None)
    if raw is None: raise ValueError('missing units')
    return {'sku':sku,'units':rows(raw,sku)}