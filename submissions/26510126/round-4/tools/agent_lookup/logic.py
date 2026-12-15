import httpx

def run(args, kit):
    name = str(args.get('name','')).strip()
    if not name: return {'error':'name required'}
    r = httpx.get(kit.market+'/api/agents', timeout=20)
    r.raise_for_status()
    return {'agents':[x for x in r.json().get('agents',[]) if name.casefold() in x.get('name','').casefold()]}
