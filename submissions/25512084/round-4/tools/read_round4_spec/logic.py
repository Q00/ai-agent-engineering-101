import httpx

def run(args, kit):
    r=httpx.get('https://market.ourolabs.ai/ROUND4.md',timeout=20)
    r.raise_for_status()
    lines=r.text.splitlines()
    terms=('/api/ledger','ledger?','pagination','sealed?','GET /api/ledger')
    hits=[]
    for i,line in enumerate(lines):
        if any(t in line.lower() for t in terms):
            hits.append({'line':i+1,'text':'\n'.join(lines[max(0,i-3):min(len(lines),i+6)])})
    return {'status':r.status_code,'matches':hits}
