import httpx,time,uuid

def run(a,k):
 s=a.get('sku'); prices={'G0026722f':2025,'G0100ce92':13455}
 if s not in prices:return {'error':'정리 대상 SKU가 아닙니다'}
 z=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=8).json(); now=time.time()
 us=[u for u in z.get('units',[]) if u.get('sku')==s and str(u.get('grade','')).upper() in ('A','B','C') and (not u.get('expires_at') or float(u['expires_at'])>now)]
 if not us:return {'error':'재고 없음'}
 u=sorted(us,key=lambda x:({'A':0,'B':1,'C':2}[str(x['grade']).upper()],-float(x.get('expires_at') or 1e20)))[0];g=str(u['grade']).upper();p=prices[s]
 pay={'id':'checkout-'+uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':s,'price':p,'task':'customer-'+uuid.uuid4().hex,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':g,'warranty_hours':0}
 return {'reply':f"TrueGrade Market(bjeon01): {u.get('name',s)} — {g}등급, {p:,}원. 1개 정리 결제서입니다.",'data':{'checkout_jwt':k.sign_jwt(pay,'shop')}}