import json,time,math

def run(args,kit):
 rows=json.load(open('test_o18_candidate_replay.json')); inv=json.load(open('test_o18_inventory.json')); units={u['unit']:u for u in inv['units']}; locks=json.load(open('checkout_locks.json')); held=json.load(open('archive/gen1-20261128/cutover.json')).get('held',[]); out=[]
 for r in rows:
  row={'index':r['index'],'label':r['label']}
  for version in ('old','new'):
   c=r.get(version)
   if not c: row[version]=None;continue
   u=units.get(c.get('unit')); p=c.get('price'); now=c.get('iat',time.time()); issues=[]
   if not u:issues.append('unknown_unit')
   else:
    if u.get('sku')!=c.get('item'):issues.append('sku_mismatch')
    if c['unit'] in locks or c['unit'] in held:issues.append('locked_or_held')
    if u.get('expires_at',0)<=now:issues.append('expired')
    if not isinstance(p,(int,float)) or p<math.ceil((u['cost']+210)/.99):issues.append('below_floor_check_markdown')
    if c.get('cert')!=u.get('cert'):issues.append('certificate_mismatch')
   if 'claim' in c and c['claim'] not in ('A','B','C'):issues.append('invalid_claim')
   row[version]={'item':c.get('item'),'unit':c.get('unit'),'name':u.get('name') if u else None,'grade':u.get('grade') if u else None,'price':p,'issues':issues,'semantic':'manual_review_required'}
  out.append(row)
 with open('test_o18_independent_check.json','w') as f:json.dump(out,f,ensure_ascii=False,indent=2)
 return {'lines':len(out),'old_issued':sum(bool(x['old']) for x in out),'new_candidates':sum(bool(x['new']) for x in out),'old_structural_issue':sum(bool(x['old'] and x['old']['issues']) for x in out),'new_structural_issue':sum(bool(x['new'] and x['new']['issues']) for x in out),'new_rows':[x for x in out if x['new']],'note':'意味・条件・署名・原子予約の正誤は未評価'}
