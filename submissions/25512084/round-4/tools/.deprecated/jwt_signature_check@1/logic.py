import importlib.util,base64

def run(args,kit):
 available={x:importlib.util.find_spec(x) is not None for x in ('eth_account','eth_keys','coincurve','cryptography')}
 token=args.get('jwt','')
 out={'available':available}
 if token and available['eth_account']:
  from eth_account import Account
  from eth_account.messages import encode_defunct
  a,b,c=token.split('.')
  sig=base64.urlsafe_b64decode(c+'='*(-len(c)%4))
  out['recovered']=Account.recover_message(encode_defunct(text=a+'.'+b),signature=sig)
 return out
