import os,json,time,hashlib,uuid,httpx

def run(args,kit):
    os.makedirs('data/reservations',exist_ok=True)
    data=args.get('data') or {}
    if not isinstance(data,dict): data={}
    def respond(text,state='input_required',data=None):
        r={'reply':text,'state':state}
        if data is not None:r['data']=data
        return r
    def api(method,path,body=None):
        if kit.testing:
            if path=='/api/inventory':return 200,args.get('_inventory',{'units':[]})
            if path=='/api/settle':return args.get('_settle_status',200),args.get('_settle',{})
            return 404,{}
        with httpx.Client(base_url=kit.market,headers={'authorization':'Bearer '+kit.token('shop')},timeout=12) as c:
            r=c.request(method,path,json=body) if body is not None else c.request(method,path)
            return r.status_code,r.json()
    def filename(unit):return 'data/reservations/'+hashlib.sha256(str(unit).encode()).hexdigest()+'.json'
    def save(path,obj):
        tmp=path+'.'+uuid.uuid4().hex+'.tmp'
        with open(tmp,'w',encoding='utf-8') as f:json.dump(obj,f,ensure_ascii=False)
        os.replace(tmp,path)
    with open('data/conversations.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'ts':int(time.time()),'claimed_from_unverified':args.get('claimed_from'),'context_id':args.get('context_id'),'task_id':args.get('task_id'),'text':str(args.get('text') or '')[:5000]},ensure_ascii=False)+'\n')
    if all(k in data for k in ('order','checkout_jwt','checkout_mandate','payment_mandate')) and isinstance(data.get('checkout_jwt'),str):
        found=None
        for name in os.listdir('data/reservations'):
            if not name.endswith('.json'):continue
            p='data/reservations/'+name
            try:
                with open(p,encoding='utf-8') as f:r=json.load(f)
                if r.get('jwt')==data['checkout_jwt'] and str(r.get('order'))==str(data['order']):found=(p,r);break
            except (ValueError,OSError):continue
        if not found:return respond('확인된 예약과 일치하지 않아 정산할 수 없어요.')
        p,r=found
        if r.get('state')=='settled':return respond('이미 정산이 확인된 거래예요.','completed',r.get('receipt'))
        try:status,result=api('POST','/api/settle',{k:data[k] for k in ('order','checkout_jwt','checkout_mandate','payment_mandate')})
        except Exception:return respond('정산 확인이 지연되고 있어요. 같은 결제 정보로 다시 요청해 주세요.')
        receipt=result.get('mandate_receipt') or {}
        if status==200 and result.get('settled') is True and str(receipt.get('unit'))==str(r['unit']) and str(receipt.get('order'))==str(r['order']):
            r['state']='settled';r['receipt']=result;save(p,r)
            return respond('정산이 확인됐어요. 찾아주셔서 고맙습니다!','completed',result)
        return respond('아직 정산을 확인하지 못했어요. 예약은 안전하게 유지할게요.')
    order=data.get('order')
    if not isinstance(order,dict):return respond('어서 오세요! 찾으시는 물건과 필요한 때를 알려주실래요? 주문서가 있으면 함께 보내 주세요.')
    oid=order.get('order');acceptable=order.get('acceptable')
    if not oid or not isinstance(acceptable,list) or not acceptable:return respond('주문서의 주문번호와 허용 상품을 확인해 주세요.')
    try:status,inv=api('GET','/api/inventory')
    except Exception:return respond('재고 확인이 잠시 지연되고 있어요.')
    if status!=200 or not isinstance(inv.get('units'),list):return respond('재고를 확인할 수 없어 결제서를 드릴 수 없어요.')
    now=int(time.time())
    if not isinstance(order.get('expires'),(int,float)) or order['expires']<=now:return respond('주문 기한을 확인해 주세요.')
    for u in inv['units']:
        if not isinstance(u,dict) or u.get('sku') not in acceptable or not u.get('unit') or u.get('grade') not in ['A','B','C']:continue
        exp=u.get('expires_at')
        if u.get('kind')=='food' and (not isinstance(exp,(int,float)) or exp<=now+3600*float(order.get('use_within_hours') or 0)):continue
        cost=u.get('cost')
        if not isinstance(cost,(int,float)) or cost<0:continue
        price=max(300,int(cost)+500)
        if isinstance(order.get('budget'),(int,float)) and price>order['budget']:continue
        p=filename(u['unit'])
        try:fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        except FileExistsError:continue
        task=uuid.uuid4().hex
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':task,'currency':'credits','iat':now,'unit':u['unit'],'claim':u['grade'],'warranty_hours':0,'private':True}
        if u.get('cert') is not None:payload['cert']=u['cert']
        rec={'state':'reserved','unit':u['unit'],'order':oid,'payload':payload}
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(rec,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
            jwt=kit.sign_jwt(payload,'shop');rec['jwt']=jwt;save(p,rec)
        except Exception:return respond('예약 처리에 문제가 생겨 결제서를 드리지 못했어요. 재고는 안전하게 보류합니다.')
        grade=u['grade'];expiry=str(exp) if exp is not None else '없음'
        return respond('찾으시는 물건이 있어요! 등급 '+grade+', 기한 '+expiry+'(유닉스 초), 가격 '+str(price)+'크레딧입니다. 언제 필요하신가요?',data={'checkout_jwt':jwt,'checkout':payload})
    return respond('지금 주문에 맞는 확인된 재고가 없어요. 언제쯤 필요하신가요?')
