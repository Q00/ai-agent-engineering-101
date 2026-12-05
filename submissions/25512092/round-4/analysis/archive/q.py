import json,re,time,urllib.request
BS=chr(92)
for l in open('logs/react.jsonl',encoding='utf-8'):
    d=json.loads(l)
    if d['action']=='fetch_url' and d['ts']>=1795532600:
        o=d['observation'].replace(BS,'')
        m=re.search(r'"restock":\{[^}]*\}',o); print('inventory@',time.strftime('%H:%M:%S',time.localtime(d['ts'])),m and m.group(0))
rows=[];a=0
while True:
    r=json.load(urllib.request.urlopen(f'https://market.ourolabs.ai/api/ledger?after={a}',timeout=30))
    if not r: break
    rows+=r;a=r[-1]['seq']
    if len(r)<500: break
sup=[r for r in rows if r['kind']=='supply' and r['data'].get('shop')=='choo-chu']
cat={x['sku']:x for x in json.load(open(r'C:/Users/108/AppData/Local/Temp/claude/957522f89e1a9e7d/f88bb339-1ccc-4774-8c65-ec889af03b03/scratchpad/api/catalog.json',encoding='utf-8'))}
print('lots',len(sup),'last supply',time.strftime('%H:%M:%S',time.localtime(sup[-1]['ts'])))
for r in sup:
    s=r['data']['sku']; c=cat.get(s,{})
    if '커피' in c.get('category',''): print('  coffee/tea lot',s,c.get('name','')[:34],'qty',r['data']['qty'],time.strftime('%H:%M',time.localtime(r['ts'])))
print('our settles',sum(1 for r in rows if r['kind']=='settle' and r['data'].get('unit') in {u for x in sup for u in x['data'].get('units',[])}))
