import httpx,datetime,time

def run(args,kit):
    start=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).replace(hour=0,minute=0,second=0,microsecond=0).timestamp()
    seq=0; out=[]
    with httpx.Client(timeout=30) as c:
        for _ in range(1000):
            r=c.get(kit.market+'/api/ledger',params={'after':seq}); r.raise_for_status(); obj=r.json()
            rows=obj if isinstance(obj,list) else obj.get('ledger',obj.get('entries',obj.get('events',obj.get('records',[]))))
            if not rows: break
            for x in rows:
                d=x.get('data') or {}
                if x.get('kind')=='settle' and x.get('ts',0)>=start and d.get('shop','').rstrip('/')==kit.shop_url.rstrip('/'):
                    out.append({'seq':x.get('seq'),'ts':x.get('ts'),'buyer':d.get('buyer'),'sku':d.get('sku'),'name':d.get('name'),'grade':d.get('grade'),'amount':d.get('amount'),'sealed':bool(d.get('sealed'))})
            nextseq=max(x.get('seq',0) for x in rows)
            if nextseq<=seq: break
            seq=nextseq
    return {'count':len(out),'sales':out,'last_seq':seq}