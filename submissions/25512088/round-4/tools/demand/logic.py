import json,time

def append(path,record,unverified):
 with open(path,'a',encoding='utf-8') as h:h.write(json.dumps({'ts':time.time(),'observation_unverified':unverified,**record},ensure_ascii=False,separators=(',',':'))+'\n')

def run(args,kit):
 kind=args.get('kind')
 # Forge regression tests run against the live agent directory.  Keep their
 # synthetic observations in memory so testing the logger never contaminates
 # the real demand and strategy evidence used by procurement.
 if kit.testing:
  state=getattr(kit,'_demand_test_state',{'strategy-events.jsonl':[],'demand.jsonl':[]})
  setattr(kit,'_demand_test_state',state)
  if kind=='read' or args.get('mode')=='read':return {k:list(v) for k,v in state.items()}
  if args.get('mode')=='record':
   observations=args.get('observations',[]);event=args.get('strategy_event')
   if not isinstance(observations,list) or any(not isinstance(x,dict) for x in observations):return {'error':'observations must be object list'}
   if event is not None and not isinstance(event,dict):return {'error':'strategy_event must be object'}
   state['demand.jsonl'].extend({'ts':time.time(),'observation_unverified':True,**x} for x in observations)
   if event is not None:state['strategy-events.jsonl'].append({'ts':time.time(),'observation_unverified':False,**event})
   return {'ok':True,'demand_records':len(observations),'event_records':1 if event is not None else 0}
  if kind not in ('event','demand'):return {'error':'invalid kind; use kind=event|demand|read or mode=record'}
  record=args.get('record')
  if not isinstance(record,dict):return {'error':'record required'}
  target='strategy-events.jsonl' if kind=='event' else 'demand.jsonl'
  state[target].append({'ts':time.time(),'observation_unverified':kind=='demand',**record})
  return {'ok':True}
 if kind=='read' or args.get('mode')=='read':
  out={}
  for f in ('strategy-events.jsonl','demand.jsonl'):
   try:
    with open(f,encoding='utf-8') as h:out[f]=[json.loads(x) for x in h if x.strip()][-100:]
   except FileNotFoundError:out[f]=[]
  return out
 if args.get('mode')=='record':
  observations=args.get('observations',[]);event=args.get('strategy_event');dc=ec=0
  if not isinstance(observations,list) or any(not isinstance(x,dict) for x in observations):return {'error':'observations must be object list'}
  for record in observations:append('demand.jsonl',record,True);dc+=1
  if event is not None:
   if not isinstance(event,dict):return {'error':'strategy_event must be object'}
   append('strategy-events.jsonl',event,False);ec=1
  return {'ok':True,'demand_records':dc,'event_records':ec}
 if kind not in ('event','demand'):return {'error':'invalid kind; use kind=event|demand|read or mode=record'}
 record=args.get('record')
 if not isinstance(record,dict):return {'error':'record required'}
 append('strategy-events.jsonl' if kind=='event' else 'demand.jsonl',record,kind=='demand')
 return {'ok':True}
