import base64,json,re,importlib.util
from pathlib import Path

def dec(s):
    if not re.fullmatch(r'[A-Za-z0-9_-]+',s): raise ValueError('base64url')
    return base64.urlsafe_b64decode(s+'='*(-len(s)%4))

def examine(token,expected):
    try:
        a,b,c=token.split('.');h=json.loads(dec(a));p=json.loads(dec(b));sig=dec(c)
        fields={k:p.get(k) for k in ('item','unit','claim','price','currency','iat')}
        out={'header_ok':h=={'alg':'EIP191','typ':'JWT'},'signature_length':len(sig),'fields':fields,'claim_keys':sorted(p),'has_certificate':bool(p.get('cert'))}
        if importlib.util.find_spec('eth_account'):
            from eth_account import Account
            from eth_account.messages import encode_defunct
            try:
                got=Account.recover_message(encode_defunct(text=a+'.'+b),signature=sig)
                out.update(recovered=got,matches_shop_wallet=got.lower()==expected.lower())
            except Exception: out['recovery_failed']=True
        return out
    except (ValueError,TypeError,AttributeError,KeyError): return {'format_error':True}

def find(rows,args,expected):
    sku=args.get('sku','G159be1f8');price=args.get('price',1850);grade=args.get('grade','C')
    since=args.get('since',1796465818 if not args.get('sku') else 0);until=args.get('until',1796465824 if not args.get('sku') else 9999999999)
    hits=[]
    for v in rows.values():
        if not isinstance(v,dict) or not isinstance(v.get('jwt'),str): continue
        x=examine(v['jwt'],expected);p=x.get('fields',{});t=p.get('iat')
        if p.get('item')==sku and p.get('price')==price and p.get('claim')==grade and type(t) is int and since<=t<=until: hits.append(x)
    return sorted(hits,key=lambda x:x['fields']['iat'],reverse=True)[:12]

def run(args,kit):
    expected=kit.address('shop')
    out={'expected_shop_wallet':expected,'available':{x:importlib.util.find_spec(x) is not None for x in ('eth_account','eth_keys','coincurve','cryptography')}}
    if args.get('incident'):
        try: rows=json.loads(Path('data/unit_holds.json').read_text())
        except FileNotFoundError: rows={}
        out.update(cached_records=len(rows),incident_matches=find(rows,args,expected))
    elif args.get('jwt'): out.update(examine(args['jwt'],expected))
    return out