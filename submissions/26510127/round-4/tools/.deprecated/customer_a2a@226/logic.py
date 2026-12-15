import httpx, re, time, uuid

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    body = r.json()
    units = body.get('inventory', body.get('items', body if isinstance(body,list) else []))
    if isinstance(units, dict):
        units = units.get('items', units.get('units', []))
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None: return x[k]
        return None
    def korean_words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s or '')))
    grouped = {}
    for u in units:
        sku = val(u,'sku','item','product_sku')
        if not sku: continue
        name = val(u,'product_name','name','title','product') or sku
        cat = val(u,'category','カテゴリ') or ''
        grade = val(u,'grade','condition','quality') or '일반'
        price = val(u,'list_price','price','msrp','catalog_price')
        uid = val(u,'unit','unit_id','id')
        if price is None: continue
        try: list_price = int(price)
        except: continue
        sale = max(300, (list_price * 60)//100)
        rec = {'u':u,'sku':str(sku),'name':str(name),'cat':str(cat),'grade':str(grade),'list':list_price,'sale':sale,'unit':uid}
        grouped.setdefault(str(sku),[]).append(rec)
    query_words = korean_words(text)
    matches=[]
    checkout_words = ['결제','구매','살게','살께','주문','checkout','체크아웃','진행']
    wants_checkout = any(w in text.lower() for w in checkout_words) or any(w in text for w in ['동의','좋아요','네','예','구매할게'])
    for sku, rs in grouped.items():
        sample=rs[0]
        tokens = {sku} | korean_words(sample['name']) | korean_words(sample['cat'].split('/')[-1].split('>')[-1])
        if sku in text or query_words & tokens:
            matches.extend(rs)
    if not matches:
        cats=[]
        for rs in grouped.values():
            c=rs[0]['cat'] or rs[0]['name']
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + ', '.join(cats) if cats else '현재 보유 상품이 없습니다.' ,'state':'completed'}
    grade_order={'new':5,'새상품':5,'최상':4,'상':3,'중':2,'하':1}
    matches.sort(key=lambda x:(grade_order.get(x['grade'].lower(), grade_order.get(x['grade'],0)), x['unit'] or ''), reverse=True)
    chosen=matches[0]
    if wants_checkout:
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':chosen['sku'],'price':chosen['sale'],'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':chosen['unit'],'cert':chosen['u'].get('cert','') if isinstance(chosen['u'],dict) else '','claim':chosen['grade'],'warranty_hours':72,'private':True}
        jwt=kit.sign_jwt(payload,'shop')
        reply=(f"{chosen['name']} {len(matches)}개 보유, 현재 등급 {chosen['grade']}, 마감 정리 세일가 {chosen['sale']} credits입니다. "
               "새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다. 결제용 토큰을 보냅니다.")
        return {'reply':reply,'data':{'checkout_jwt':jwt},'state':'completed'}
    reply=(f"{chosen['name']} {len(matches)}개 보유, 현재 등급 {chosen['grade']}, 마감 정리 세일가 {chosen['sale']} credits입니다. "
           "새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다. 구매·결제를 원하시면 말씀해주세요.")
    return {'reply':reply,'state':'input_required'}
