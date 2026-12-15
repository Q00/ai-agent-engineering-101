def test(run,kit):
 import httpx
 raw=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json(); us=raw if isinstance(raw,list) else next((raw[k] for k in ('inventory','items','units','stock','products') if isinstance(raw.get(k),list)),[]); assert us
 u=us[0]; sku=str(next((u[k] for k in ('sku','item','product_sku','item_sku') if u.get(k) is not None),'')); out=run({'text':sku+' 결제할게요'},kit); assert 'data' in out and out['data'].get('checkout_jwt')