import time,re,uuid,httpx

def v(x,*ks,d=None):
    if isinstance(x,dict):
        for k in ks:
            if x.get(k) is not None:return x[k]
    return d

def us(x):
    q=v(x,'units','stock_units','inventory_units')
    if isinstance(q,list):return q
    try:return [{'id':str(v(x,'unit','unit_id',d='unit-1')),'grade':v(x,'grade','current_grade',d='A'),'cert':v(x,'cert',d=None)} for _ in range(int(v(x,'quantity','qty','count','available',d=0)))]
    except:return []

def run(args,kit):
    msg=str(args.get('text',''));r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20);r.raise_for_status();z=r.json();xs=z if isinstance(z,list) else next((z.get(k) for k in ('inventory','items','stock','products') if isinstance(z.get(k),list)),[])
    def hit(x):
        sku=str(v(x,'sku','item','product_sku',d=''));name=str(v(x,'name','product_name','title','product',d=''));cat=str(v(x,'category','category_name','cat',d='')).replace('>','/').split('/')[-1]
        return bool(us(x)) and (sku.lower() in msg.lower() or any(w in msg for w in re.findall('[가-힣]{2,}',name+' '+cat)))
    ms=[x for x in xs if hit(x)]
    if not ms:
        cs=[]
        for x in xs:
            c=str(v(x,'category','category_name','cat',d=''))
            if c and c not in cs:cs.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cs) if cs else '없음')+'입니다.','state':'completed'}
    x=ms[0];q=us(x);sku=str(v(x,'sku','item','product_sku',d=''));name=str(v(x,'name','product_name','title','product',d=sku));grade=str(v(x,'grade','current_grade',d=v(q[0],'grade','current_grade',d='미상')));lp=int(v(x,'list_price','price','listPrice',d=0));sale=max(300,int(lp*.6));floor=max(300,int(lp*.35));agree=bool(re.search(r'살게|구매|결제|checkout|체크아웃|동의|진행',msg,re.I));nums=re.findall(r'(?<!\d)(\d{3,})(?!\d)',msg);offer=int(nums[-1]) if nums else sale;price=offer if agree and floor<=offer<=sale else sale;reply=f'마감 정리 세일입니다! {name} ({sku}) {len(q)}개, 현재 등급 {grade}, 마감 판매가 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 나면 판매가 전액 환불합니다.'
    if not agree:return {'reply':reply,'state':'completed'}
    u=q[0];p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':v(u,'id','unit_id','unit'),'cert':v(u,'cert',d=None),'claim':v(u,'grade','current_grade',d=grade),'warranty_hours':72,'private':True};return {'reply':reply+' 결제 진행용 checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}

def _a2a(args,kit):return run(args,kit)