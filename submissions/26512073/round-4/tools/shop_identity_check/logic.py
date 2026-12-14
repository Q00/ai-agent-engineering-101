import httpx

def compare(rows,name,url,wallet):
 return {'local_url':url,'local_wallet':wallet,'listed':[{'url':s['url'],'wallet':s['pubkey'],'url_match':s['url']==url,'wallet_match':s['pubkey'].lower()==wallet.lower()} for s in rows if s['name']==name]}

def run(args,kit):
 r=httpx.get(kit.market+'/api/shops',timeout=8); r.raise_for_status()
 return compare(r.json()['shops'],kit.name,kit.shop_url,kit.address('shop'))