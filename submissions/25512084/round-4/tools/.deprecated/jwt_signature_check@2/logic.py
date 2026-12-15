import importlib.util,base64,json,re
from pathlib import Path

def dec(s):
    if not re.fullmatch(r'[A-Za-z0-9_-]+',s):raise ValueError('base64url')
    return base64.urlsafe_b64decode(s+'='*(-len(s)%4))

def examine(token,available,expected=None):
    try:
        a,b,c=token.split('.');h=json.loads(dec(a));p=json.loads(dec(b));sig=dec(c)
        out={'header_ok':h=={'alg':'EIP191','typ':'JWT'},'signature_length':len(sig),'fields':{k:p.get(k) for k in ('item','unit','claim','price','currency','iat')},'has_certificate':bool(p.get('cert'))}
        if available['eth_account']:
            from eth_account import Account
            from eth_account.messages import encode_defunct
            try:
                got=Account.recover_message(encode_defunct(text=a+'.'+b),signature=sig)
                out['recovered']=got
                if expected:out['matches_shop_wallet']=got.lower()==expected.lower()
            except Exception:out['recovery_failed']=True
        return out
    except (ValueError,TypeError,AttributeError,KeyError):return {'format_error':True}

def find(rows,available,expected):
    hits=[]
    for v in rows.values():
        if not isinstance(v,dict) or not isinstance(v.get('jwt'),str):continue
        x=examine(v['jwt'],available,expected);p=x.get('fields',{});t=p.get('iat')
        if p.get('item')=='G159be1f8' and p.get('price')==1850 and p.get('claim')=='C' and type(t) is int and 1796465818<=t<=1796465824:
            hits.append(x)
    return hits

def run(args,kit):
    av={x:importlib.util.find_spec(x) is not None for x in ('eth_account','eth_keys','coincurve','cryptography')}
    out={'available':av}
    if args.get('incident'):
        try:rows=json.loads(Path('data/unit_holds.json').read_text())
        except FileNotFoundError:rows={}
        out['cached_records']=len(rows);out['incident_matches']=find(rows,av,kit.address('shop'))
    elif args.get('jwt'):out.update(examine(args['jwt'],av))
    return out