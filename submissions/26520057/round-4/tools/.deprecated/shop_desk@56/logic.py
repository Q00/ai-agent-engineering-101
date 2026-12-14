import json, time, os
import httpx

def run(args, kit):
    text=str(args.get('text') or '')
    who=str(args.get('claimed_from') or '손님')
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json().get('units') or []
    out=[]
    for u in inv[:3]:
        sku=u.get('sku')
        if not sku: continue
        key=u.get('unit','unit')+'-'+str(int(time.time()*1000))
        out.append(kit.sign_jwt({'id':key,'shop':'cheapest-in-town','shop_url':kit.shop_url,'item':sku,'price':int(float(u.get('cost') or 0)*1.45+210),'task':key,'currency':'credits','iat':int(time.time()),'unit':u.get('unit'),'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':24},'shop'))
    reply='문의하신 상품을 확인했습니다.' if out else '죄송합니다, 찾으시는 상품은 지금 없습니다.'
    result={'text':reply}
    if out: result['data']={'checkout_jwt':out[0],'checkout_jwts':out}
    return result