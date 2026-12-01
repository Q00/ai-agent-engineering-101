import sqlite3, os, json, time, httpx

def run(args, kit):
    db='.runtime/local_campaign_prices.sqlite'
    if not os.path.exists(db): return {'ok':False,'error':'campaign_not_registered'}
    epoch=int(args['epoch']); now=int(args.get('now',time.time())); sku=args['sku']; unit=args['unit']
    c=sqlite3.connect(db); r=c.execute('SELECT price,cost,fee,valid_until FROM prices WHERE epoch=? AND sku=? AND unit=?',(epoch,sku,unit)).fetchone()
    if not r or now>r[3] or int(args.get('valid_until',r[3]))!=r[3]: return {'ok':False,'error':'price_mismatch_or_expired'}
    if int(r[0])!=5415 or args.get('kind')!='flash': return {'ok':False,'error':'policy_reject'}
    text=args.get('text') or f'반짝 할인: {sku} 1개, {r[0]} credits (유효 {now}~{r[3]})'
    if kit.testing: return {'ok':True,'dry_run':True,'price':r[0],'text':text}
    token=kit.token('shop')
    res=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+token},json={'text':text,'refs':[]},timeout=20)
    if res.status_code!=200: return {'ok':False,'status':res.status_code,'body':res.text}
    return {'ok':True,'post':res.json(),'price':r[0]}
