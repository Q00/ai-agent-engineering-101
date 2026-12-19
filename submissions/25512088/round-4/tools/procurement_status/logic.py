import json
import re

def verified_sale_after(entries, threshold, sku=None):
 for row in entries if isinstance(entries,list) else []:
  if not isinstance(row,dict) or row.get('settled') is not True:continue
  if sku is not None and row.get('sku')!=sku:continue
  try:
   if float(row.get('settled_at',row.get('ts',0)))>float(threshold):return True
  except (TypeError,ValueError):continue
 return False

def status_from_document(d, entries=None, last_commit=None):
 if not isinstance(d,dict):
  return {'exists': True, 'paused': None, 'state': 'unreadable', 'can_evaluate': False, 'allow_skus': []}
 paused=d.get('paused')
 threshold=d.get('release_after_verified_sale_at',0);required_sku=None
 if isinstance(last_commit,dict) and last_commit.get('state')=='committed' and isinstance(last_commit.get('sku'),str):
  try:commit_at=float(last_commit.get('received_at',last_commit.get('committed_at',0)))
  except (TypeError,ValueError):commit_at=0
  try:baseline=float(threshold)
  except (TypeError,ValueError):baseline=0
  if commit_at>baseline:threshold=commit_at;required_sku=last_commit['sku']
 if d.get('hard_freeze') is True and not verified_sale_after(entries,threshold,required_sku):
  return {
   'exists': True, 'paused': True, 'state': 'hard_frozen',
   'can_evaluate': False, 'allow_skus': [],
   'note': 'Procurement is blocked until a newer verified settlement is recorded.'
  }
 # The operator list is a priority queue, not an unordered allow-set.  Keep
 # its first valid occurrence so a proven stockout is evaluated before a
 # speculative breadth candidate, while still suppressing duplicates.
 allow=[]
 for value in d.get('allow_skus',[]):
  sku=str(value)
  if re.fullmatch(r'G[0-9a-f]{8}',sku) and sku not in allow:allow.append(sku)
 if paused is True and allow:
  return {
   'exists': True, 'paused': True, 'state': 'restricted',
   'can_evaluate': True, 'allow_skus': allow,
   'next_action': {'tool':'supply_pay','args':{'mode':'auto_many','skus':allow}},
   'note': 'Only these SKUs may be evaluated; supply_pay still enforces every demand, grade, shelf-life, loss, stock, cash, and idempotency gate.'
  }
 if paused is True:
  return {'exists': True, 'paused': True, 'state': 'paused', 'can_evaluate': False, 'allow_skus': []}
 if paused is False:
  return {'exists': True, 'paused': False, 'state': 'open', 'can_evaluate': True, 'allow_skus': []}
 return {'exists': True, 'paused': None, 'state': 'unreadable', 'can_evaluate': False, 'allow_skus': []}

def run(args, kit):
 if kit.testing and isinstance(args,dict) and args.get('mode')=='test_document':
  return status_from_document(args.get('document'),args.get('entries'),args.get('last_commit'))
 try:
  with open('procurement-paused.json', encoding='utf-8') as f: d=json.load(f)
  try:
   with open('proven-sale-prices.json', encoding='utf-8') as f: entries=json.load(f).get('entries',[])
  except (OSError,ValueError,AttributeError):entries=[]
  try:
   with open('last-supply-commit.json', encoding='utf-8') as f: last_commit=json.load(f)
  except (OSError,ValueError):last_commit={}
  result=status_from_document(d,entries,last_commit)
  # Kit v5.3 now owns the short supply window in its deterministic control
  # thread.  Returning the same restricted next_action to the LLM made it run
  # the identical 60-second auto_many path again, delaying household follow-up
  # messages until the kit emitted a busy fallback.  The controller reads the
  # operator allow-list directly, so the model-facing status must be a hold.
  if result.get('state')=='restricted':
   return {
    'exists': True, 'paused': True, 'state': 'controller_owned',
    'can_evaluate': False, 'allow_skus': [],
    'note': 'The deterministic kit control thread owns procurement. Do not call supply_pay; remain available for customer A2A.'
   }
  return result
 except FileNotFoundError:
  return {'exists': False, 'paused': None, 'state': 'unreadable', 'can_evaluate': False, 'allow_skus': []}
 except (OSError, ValueError):
  return {'exists': True, 'paused': None, 'state': 'unreadable', 'can_evaluate': False, 'allow_skus': [], 'error': 'unreadable'}
