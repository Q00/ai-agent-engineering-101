import json,os,httpx,time

def run(args,kit):
    path='data/supply_budget.json'
    if os.path.exists(path):
        with open(path,encoding='utf-8') as f:s=json.load(f)
    else:s={'committed':0,'pending':None,'purchases':[]}
    def save():
        os.makedirs('data',exist_ok=True)
        with open(path+'.tmp','w',encoding='utf-8') as f:json.dump(s,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
        os.replace(path+'.tmp',path)
    if kit.testing:
        save()
        with open(path,encoding='utf-8') as f:check=json.load(f)
        return {'test':True,'stored':check==s,'sku':'Ge7c7a1f6'}
    if s.get('pending'):return {'error':'미확정 매입이 있어 추가 지급을 보류합니다','pending':s['pending']}
    if s.get('purchases'):return {'error':'최초 매입 완료: 판매 확인 및 재입고 검증 전 추가 매입 보류'}
    if s['committed']>=300000:return {'error':'누적 한도'}
    sku='Ge7c7a1f6'
    with httpx.Client(base_url=kit.market,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20) as c:
        window=c.get('/api/restock');window.raise_for_status();w=window.json()
        if not w.get('open'):return {'open':False,'window':w}
        q=c.post('/api/supply',json={'sku':sku,'qty':1})
        if q.status_code!=402:return {'quote_status':q.status_code,'body':q.json()}
        v=q.json();total=v.get('total');pay=v.get('pay') or {}
        if not isinstance(total,int) or total<=0 or total>50000 or s['committed']+total>300000 or not all(k in pay for k in ('to','wei','data')):return {'error':'견적 또는 한도 불일치','quote':v}
        chain=c.get('/api/chain');chain.raise_for_status();ch=chain.json()
        if int(pay['wei'])!=total*int(ch['credit_wei']):return {'error':'견적 금액과 체인 금액 불일치'}
        s['committed']+=total;s['pending']={'sku':sku,'total':total,'quote':v['quote'],'phase':'before_pay','ts':int(time.time())};save()
        tx=kit.pay(pay['to'],int(pay['wei']),pay['data'],role='shop')
        s['pending']['tx_hash']=tx;s['pending']['phase']='paid';save()
        r=c.post('/api/supply',json={'quote':v['quote'],'tx_hash':tx})
        try:body=r.json()
        except Exception:body={'raw':r.text}
        if r.status_code==200 and isinstance(body.get('units'),list) and len(body['units'])==1:
            s['purchases'].append({'sku':sku,'total':total,'tx_hash':tx,'response':body});s['pending']=None;save()
            return {'purchased':True,'total':total,'tx_hash':tx,'body':body}
        return {'purchased':False,'status':r.status_code,'body':body,'pending':s['pending']}
