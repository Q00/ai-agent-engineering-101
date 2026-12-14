import json,re,os,time,math,httpx
LLM='http://127.0.0.1:47200/v1/chat/completions'
def hl(u):
    try:return (float(u.get('expires_at'))-time.time())/3600
    except:return None
def run(args,kit):
    t=str(args.get('text') or ''); who=str(args.get('claimed_from') or '손님'); now=time.time()
    us=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    us=[u for u in us if hl(u) is None or hl(u)>0.5]
    G={}
    for u in us:G.setdefault(u['sku'],[]).append(u)
    picks=[]
    for s in re.findall(r'(?i)G[0-9a-f]{8}',t):
        s='G'+s[1:].lower()
        if s in G:picks.append(s)
    if not picks:
        for s in G:
            if any(w in G[s][0].get('name','') for w in re.findall(r'[가-힣]{2,}',t)):picks.append(s)
    js=[];items=[]
    for s in picks[:3]:
        u=G[s][0];p=int(math.ceil((float(u.get('cost') or 0)*1.45+210)/99)*100)
        k=u['unit']+'-'+str(int(now*1000))
        js.append(kit.sign_jwt({'id':k,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':s,'price':p,'task':k,'currency':'credits','iat':int(now),'unit':u['unit'],'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24},'shop'))
        items.append({'상품':u.get('name'),'SKU':s,'개당':p,'등급':u.get('grade')})
    if items:
        plain=' / '.join(x['상품']+' ('+x['SKU']+') 개당 '+format(x['개당'],',')+'크레딧, '+str(x['등급'])+'등급' for x in items)+'. 서명된 결제서(checkout_jwt)를 함께 보내드리니 바로 결제하시면 됩니다.'
    else:plain='죄송합니다, 찾으시는 상품은 지금 없습니다.'
    return {'text':plain,**({'data':{'checkout_jwt':js[0],'checkout_jwts':js}} if js else {})}