import httpx, re, json, os, time

def run(args, kit):
    url=kit.market.rstrip('/')+'/rules'
    r=httpx.get(url,timeout=20)
    text=r.text
    # strip tags, retain meaningful text
    plain=re.sub(r'<(script|style)[^>]*>.*?</\\1>',' ',text,flags=re.S|re.I)
    plain=re.sub(r'<[^>]+>',' ',plain)
    plain=re.sub(r'\\s+',' ',plain).strip()
    patches=[]
    for m in re.finditer(r'(Patch\\s+[0-9.]+)\\s+([^<]{0,80}?)(?=Patch\\s+[0-9.]+|$)',plain,re.I):
        patches.append({'patch':m.group(1),'text':m.group(2).strip()[:500]})
    # fallback capture known patch labels and nearby text
    if not patches:
        for m in re.finditer(r'Patch\\s+[0-9.]+',plain,re.I): patches.append({'patch':m.group(0),'text':plain[m.start():m.start()+500]})
    out={'checked_at':int(time.time()),'status':r.status_code,'patches':patches[:20],'excerpt':plain[:4000]}
    old=None
    try:
        with open('rules_watch.json') as f: old=json.load(f)
    except Exception: pass
    changed=not old or old.get('excerpt')!=out['excerpt']
    out['changed']=changed
    with open('rules_watch.json','w') as f: json.dump(out,f,ensure_ascii=False)
    return out