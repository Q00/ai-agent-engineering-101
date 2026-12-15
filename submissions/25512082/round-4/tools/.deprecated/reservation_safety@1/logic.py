import hashlib,json

def simulate(events):
 s={'offers':{},'payments':{},'settled':set(),'refunds':set(),'released':False,'blocked':False}
 for e in events:
  op=e['op']
  if op=='offer':
   h=hashlib.sha256(e['jwt'].encode()).hexdigest(); s['offers'][h]={'unit':e['unit'],'replaces':e.get('replaces')}
  elif op=='payment':
   tx=e['tx']; old=s['payments'].get(tx)
   if old and old!=e: s['blocked']=True
   else: s['payments'][tx]=e
   if s['released']: s['blocked']=True
  elif op=='settle': s['settled'].add(e['tx'])
  elif op=='release':
   # Observation cannot prove future absence of payment: no expiry or revocation.
   s['blocked']=True
  elif op=='refund':
   p=s['payments'].get(e['tx'])
   if not p or e['tx'] in s['settled'] or e['tx'] in s['refunds'] or e['to'].lower()!=p['sender'].lower() or not e.get('receipt_final') or e.get('gas_wei') is None: s['blocked']=True
   else: s['refunds'].add(e['tx'])
 return {'offers':s['offers'],'payments':s['payments'],'settled':sorted(s['settled']),'refunds':sorted(s['refunds']),'released':s['released'],'blocked':s['blocked']}
def run(args,kit):
 return {'mode':'offline simulation only','release_enabled':False,'automatic_refund_enabled':False,'persistence_implemented':False,'chain_scanning_implemented':False,'events_result':simulate(args.get('events',[])),'warning':'No expiry or revocation: observed absence of payment cannot make release safe. Real operation requires persistent atomic state, finalized chain and ledger reconciliation, and operator approval.'}