import httpx, re, json, time

def run(args, kit):
    r=httpx.get(kit.market.rstrip('/')+'/rules',timeout=20)
    html=r.text
    html=re.sub(r'<(script|style)[^>]*>.*?</\1>',' ',html,flags=re.S|re.I)
    plain=re.sub(r'<[^>]+>',' ',html)
    plain=re.sub(r'\s+',' ',plain).strip()
    patches=[]
    for m in re.finditer(r'(Patch\s+[0-9.]+)\s+([^P]{0,500}?)(?=Patch\s+[0-9.]+|$)',plain,re.I):
        patches.append({'patch':m.group(1),'text':m.group(2).strip()[:500]})
    if not patches:
        for m in re.finditer(r'Patch\s+[0-9.]+',plain,re.I): patches.append({'patch':m.group(0),'text':plain[m.start():m.start()+500]})
    out={'checked_at':int(time.time()),'status':r.status_code,'patches':patches[:20],'excerpt':plain[:4000]}
    try:
        with open('rules_watch.json') as f: old=json.load(f)
    except Exception: old={}
    out['changed']=old.get('excerpt')!=out['excerpt']
    with open('rules_watch.json','w') as f: json.dump(out,f,ensure_ascii=False)
    return out