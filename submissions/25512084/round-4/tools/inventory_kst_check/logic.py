from datetime import datetime, timezone, timedelta
import httpx
KST=timezone(timedelta(hours=9))
def stamp(v):
    if v is None:return None
    try:
        n=float(v); dt=datetime.fromtimestamp(n/1000 if n>100000000000 else n,timezone.utc)
    except (ValueError,TypeError):
        dt=datetime.fromisoformat(str(v).replace('Z','+00:00'))
        if dt.tzinfo is None:dt=dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(KST).isoformat(timespec='seconds')
def unpack(body):
    if isinstance(body,list):return body
    if isinstance(body,dict):
        for k in ('items','units','inventory','stock','products','data','body'):
            if k in body:
                rows=unpack(body[k])
                if rows is not None:return rows
    return None
def run(args,kit):
    sku=str(args['sku']).strip()
    if not sku:raise ValueError('sku required')
    with httpx.Client(base_url=kit.market,timeout=7,headers={'Authorization':'Bearer '+kit.token('shop')}) as c:
        r=c.get('/api/inventory')
        if r.status_code==404:r=c.get('/api/shop/inventory')
        r.raise_for_status()
    raw=unpack(r.json())
    if raw is None:raise ValueError('missing units')
    return {'sku':sku,'units':[{'unit':x.get('unit'),'grade':x.get('grade'),'expires_kst':stamp(x.get('expires_at'))} for x in raw if isinstance(x,dict) and str(x.get('sku','')).casefold()==sku.casefold()]}