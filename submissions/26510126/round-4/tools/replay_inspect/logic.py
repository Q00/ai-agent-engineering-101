import json,os,collections

def run(args,kit):
 p=os.path.expanduser('~/.hermes/state/round4_replay_last.json'); d=json.load(open(p)); a=d.get('lines',[]); counts=collections.Counter(('checkout' if x.get('checkout') else 'none',str(x.get('ok')),str(x.get('expect'))) for x in a); return {'meta':{k:v for k,v in d.items() if k!='lines'},'counts':[[list(k),v] for k,v in counts.items()],'wrong':[x for x in a if x.get('checkout') and not x.get('ok')], 'right':[x for x in a if x.get('checkout') and x.get('ok')]}
