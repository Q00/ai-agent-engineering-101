import httpx

def run(args, kit):
    r=httpx.get('https://market.ourolabs.ai/ROUND4.md',timeout=20)
    r.raise_for_status()
    text=r.text
    lines=text.splitlines()
    keys=('ledger','sealed','pagination','settlement')
    out=[]
    for i,line in enumerate(lines):
        if any(k in line.lower() for k in keys):
            out.append('\n'.join(lines[max(0,i-2):min(len(lines),i+5)]))
    return {'status':r.status_code,'matches':out[:80]}
