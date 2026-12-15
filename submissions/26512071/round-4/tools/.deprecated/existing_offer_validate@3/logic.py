import json,base64,urllib.request

def dec(s): return base64.urlsafe_b64decode(s+'='*(-len(s)%4))
def state():
    with open('checkout_state_v3.json',encoding='utf-8') as f:return json.load(f)
def get(k,p):
    r=urllib.request.Request(k.market+p,headers={'authorization':'Bearer '+k.token('shop')})
    with urllib.request.urlopen(r,timeout=10) as x:return json.loads(x.read())
def validate(k):
    q=state()['reservations']['q4']; tok=q.get('jwt') or q.get('token'); ps=tok.split('.')
    if len(ps)!=3: raise ValueError()
    pay=json.loads(dec(ps[1])); certwrap=pay.get('cert')
    if pay.get('id')!='kimchyoungman' or pay.get('shop')!='kimchyoungman' or pay.get('item')!='G0026722f' or pay.get('unit')!='u-668328692249' or pay.get('task')!='q4': raise ValueError()
    if pay.get('price')!=4500 or pay.get('currency')!='credits' or pay.get('claim')!='A' or pay.get('warranty_hours')!=0 or pay.get('shop_url')!=k.shop_url: raise ValueError()
    if not isinstance(certwrap,dict) or not isinstance(certwrap.get('cert'),dict) or not certwrap.get('sig'): raise ValueError()
    from eth_account import Account
    from eth_account.messages import encode_defunct
    if Account.recover_message(encode_defunct(text=ps[0]+'.'+ps[1]),signature=dec(ps[2])).lower()!=k.address('shop').lower(): raise ValueError()
    inv=get(k,'/api/inventory'); units=inv.get('units',[]) if isinstance(inv,dict) else inv
    u=next((x for x in units if x.get('unit')==pay['unit'] or x.get('unit_id')==pay['unit']),None)
    c=certwrap['cert']
    if not u or u.get('sku')!=pay['item'] or u.get('list_price')!=pay['price'] or u.get('grade')!=c.get('grade') or u.get('cert')!=c: raise ValueError()
    if not get(k,'/api/chain').get('credit_wei'): raise ValueError()
    return {'verified':True,'price':pay['price'],'name':u.get('name') or u.get('product_name') or pay['item']}
def run(args,kit):
    if kit.testing:return {'verified':False,'price':None,'name':None}
    try:return validate(kit)
    except Exception:return {'verified':False,'price':None,'name':None}
