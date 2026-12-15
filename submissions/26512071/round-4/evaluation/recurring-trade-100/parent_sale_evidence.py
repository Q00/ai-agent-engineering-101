"""Read-only exact sold-unit evidence verification. No endpoint calls, wallet access or authority writes.
A caller must supply a complete, provenance-validated public ledger and authenticated raw sealed responses.
Public commitments and the exact signed checkout hash bind data; this helper cannot authenticate arbitrary files.
"""
import base64,hashlib,json,pathlib

def verify(root, public_rows, receipt_paths, aliases):
 root=pathlib.Path(root);out=[];seen=set()
 for path in receipt_paths:
  body=json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
  if not isinstance(body,list)or len(body)!=1:raise ValueError('receipt_not_exactly_one')
  rec=body[0];data=rec['data'];seq=rec['seq']
  if seq in seen or rec['kind']!='settle':raise ValueError('duplicate_or_not_settlement')
  seen.add(seq)
  matches=[x for x in public_rows if x['seq']==seq]
  if len(matches)!=1 or matches[0].get('kind')!='settle' or matches[0].get('round')!=4:raise ValueError('public_settlement_missing')
  public=matches[0]['data']
  if public['order']!=data['order']or data['shop']not in aliases or public['shop']!=data['shop']or public['sealed']!=rec['sealed']:raise ValueError('public_identity_mismatch')
  canonical=json.dumps(data,sort_keys=True,separators=(',',':'),ensure_ascii=False)
  if hashlib.sha256((rec['salt']+canonical).encode()).hexdigest()!=rec['sealed']:raise ValueError('sealed_commitment_mismatch')
  sku=data['sku'];unit=data['unit']
  if data['item']!=sku or not isinstance(sku,str)or not __import__('re').fullmatch(r'G[0-9a-fA-F]{8}',sku):raise ValueError('sku_mismatch')
  journal=json.loads((root/'demand_checkout_records'/f'{sku}.json').read_text(encoding='utf-8'))
  candidates=[v for v in journal['reservations'].values()if v.get('state')=='SIGNED'and v.get('unit')==unit]
  if len(candidates)!=1:raise ValueError('journal_binding_missing')
  entry=candidates[0];payload=entry['payload']
  if payload['item']!=sku or payload['unit']!=unit or payload['price']!=data['amount']or payload['claim']!=data['claim']:raise ValueError('journal_terms_mismatch')
  digest=base64.urlsafe_b64encode(hashlib.sha256(entry['jwt'].encode()).digest()).decode().rstrip('=')
  if digest!=data['checkout_hash']:raise ValueError('checkout_hash_mismatch')
  out.append({'seq':seq,'order':data['order'],'sku':sku,'unit':unit,'grade':data['grade'],'amount':data['amount'],'sealed_commitment_verified':True,'journal_binding_verified':True,'checkout_hash_verified':True,'source_file':str(pathlib.Path(path).name)})
 return out
