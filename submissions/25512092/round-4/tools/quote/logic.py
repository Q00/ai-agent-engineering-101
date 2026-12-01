import json,math,re,time,httpx

def run(a,k):
    key=a.get('customer_key'); s=str(a.get('query') or '')
    sf='test_state.json' if k.testing else 'handler_state.json'
    try: st=json.load(open(sf,encoding='utf-8'))
    except: st={}
    if k.testing and '_inventory' in a: us=a['_inventory']
    else: us=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15).json()['units']
    n=time.time(); rs=[]
    for u in us:
        h=((u.get('expires_at') or 9e12)-n)/3600
        if h<=0: continue
        if any(x not in u.get('name','') for x in re.findall('[가-힣A-Za-z]+',s) if len(x)>1 and x not in '상품재고가격등급있나요주세요알려얼마'):
            continue
        c=u.get('cost',0); fl=max(300,math.ceil(c*(.2 if h<=6 else .4))) if h<=24 else math.ceil((c*1.1+210)/.99)
        p=fl if h<=24 else (u.get('list_price') or fl)*({'A':.8,'B':.75}.get(u.get('grade'),0) if any(x in u.get('name','') for x in '채소나물과일김치생수') else 1.05)
        rs.append((h,p,u))
    if not rs: return {'ok':False,'others':[],'say':'그 상품은 지금 없습니다. 대신 있는 상품: '}
    rs.sort(key=lambda x:(x[0]>24,x[1])); h,p,u=rs[0]; name=u['name']; gr=u.get('grade','?')
    if ('A등급' in s and gr!='A') or ('B등급' in s and gr not in ('A','B')) or ('임박 말고' in s and h<=24):
        return {'ok':False,'others':[name],'say':f'말씀하신 등급·기한 조건에 맞는 재고가 없습니다. 지금 있는 것: {name} {gr}등급, 약 {round(h) or 1}시간 뒤 만료.'}
    st.setdefault('offers',{})[key]={'sku':u['sku'],'price':round(p),'unit':u['unit'],'grade':gr,'ts':int(n)}
    json.dump(st,open(sf,'w',encoding='utf-8'),ensure_ascii=False)
    return {'ok':True,'sku':u['sku'],'name':name,'grade':gr,'price':round(p),'expires_h':round(h,1),'others':[],'say':f'{name} {gr}등급(소비기한 약 {round(h/24)}일), {round(p):,}크레딧입니다. 구매하시려면 원하시는 상품 이름을 말씀해 주세요. 바로 결제서를 드려요.'}