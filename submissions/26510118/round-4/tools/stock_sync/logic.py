import json,os,re,time,tempfile
STOCK='data/tables/stock.json'; POLICY='data/policy.json'; EDIT='app-data/stock_edit.json'; LOG='data/meta/changes.jsonl'
def load(p):
 with open(p,encoding='utf-8') as f:return json.load(f)
def ts(x):
 if isinstance(x,(int,float)) and not isinstance(x,bool):return float(x)
 if isinstance(x,str):
  try:return float(x)
  except ValueError:
   try:
    from datetime import datetime
    return datetime.fromisoformat(x.replace('Z','+00:00')).timestamp()
   except ValueError:return 0
 return 0
def evaluate(t,p,now):
 problems=[]; targets={}; expired=[]; seen=set()
 if not isinstance(t,dict):return {'ok':False,'problems':['재고표 객체 오류'],'same':False,'restock_targets':{},'diff':{},'expired':[]}
 items=t.get('items'); never=t.get('never_buy',[])
 if not isinstance(items,list):problems.append('items 배열 오류');items=[]
 if not isinstance(never,list):problems.append('never_buy 배열 오류');never=[]
 banned=set()
 for x in never:
  s=x.get('sku') if isinstance(x,dict) else x
  if isinstance(s,str):banned.add(s)
  else:problems.append('never_buy SKU 오류')
 for i,x in enumerate(items):
  if not isinstance(x,dict):problems.append('items[%d] 객체 오류'%i);continue
  sku=x.get('sku'); label=str(sku or i); kind=x.get('kind'); target=x.get('target'); price=x.get('expected_price'); status=x.get('status')
  if not isinstance(sku,str) or not re.fullmatch(r'G[0-9a-fA-F]{8}',sku):problems.append(label+': SKU 오류')
  if isinstance(sku,str):
   if sku in seen:problems.append(label+': SKU 중복')
   seen.add(sku)
   if sku in banned:problems.append(label+': never_buy 중복')
  if kind not in ('정식','시험','임시'):problems.append(label+': kind 오류')
  if type(target) is not int or not 1<=target<=3:problems.append(label+': target 오류')
  if type(price) is not int or price<=0:problems.append(label+': expected_price 오류')
  if status not in ('active','paused'):problems.append(label+': status 오류')
  expiry=ts(x.get('expires_at'))
  if kind=='임시' and not expiry:problems.append(label+': 임시 기한 오류')
  gone=kind=='임시' and expiry and expiry<=now
  if gone:expired.append(sku)
  if isinstance(sku,str) and status=='active' and not gone and kind in ('정식','시험','임시') and type(target) is int and 1<=target<=3 and type(price) is int and price>0:targets[sku]={'target':target,'expected_price':price}
 a=p.get('adjustable',{}) if isinstance(p,dict) else {}; before=a.get('restock_targets',{}) if isinstance(a,dict) else {}
 if not isinstance(before,dict):problems.append('정책 restock_targets 객체 오류');before={}
 diff={k:{'before':before.get(k),'after':targets.get(k)} for k in sorted(set(before)|set(targets)) if before.get(k)!=targets.get(k)}
 return {'ok':not problems,'problems':problems,'same':not diff,'restock_targets':targets,'diff':diff,'expired':expired}
def run(args,kit):
 op=args.get('op')
 if op not in ('check','import'):return {'ok':False,'problems':['op 오류']}
 try:
  table=load(STOCK);policy=load(POLICY);edit=load(EDIT) if os.path.exists(EDIT) else None
  if not isinstance(table,dict):return {'ok':False,'problems':['재고표 객체 오류'],'same':False,'restock_targets':{},'diff':{},'pending_edit':False,'expired':[]}
  pending=isinstance(edit,dict) and ts(edit.get('updated_at'))>ts(table.get('updated_at'))
  if op=='check':
   r=evaluate(table,policy,time.time());r['pending_edit']=pending;return r
  if not pending:return {'ok':False,'problems':['새 웹앱 편집이 없습니다'],'pending_edit':False}
  r=evaluate(edit,policy,time.time());r['pending_edit']=True
  if not r['ok']:return r
  new=dict(edit);new['updated_at']=int(time.time());new['updated_by']='owner-webapp'
  old_by={x.get('sku'):x for x in table.get('items',[]) if isinstance(x,dict) and isinstance(x.get('sku'),str)};new_by={x.get('sku'):x for x in new.get('items',[]) if isinstance(x,dict) and isinstance(x.get('sku'),str)}
  changes={k:{'before':old_by.get(k),'after':new_by.get(k)} for k in sorted(set(old_by)|set(new_by)) if old_by.get(k)!=new_by.get(k)}
  dry=bool(args.get('dry_run')) or kit.testing
  if not dry:
   os.makedirs(os.path.dirname(STOCK),exist_ok=True);os.makedirs(os.path.dirname(LOG),exist_ok=True)
   fd,tmp=tempfile.mkstemp(prefix='.stock-',dir=os.path.dirname(STOCK))
   try:
    with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(new,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
    os.replace(tmp,STOCK)
   finally:
    if os.path.exists(tmp):os.unlink(tmp)
   with open(LOG,'a',encoding='utf-8') as f:f.write(json.dumps({'at':new['updated_at'],'kind':'stock_import','before':table,'after':new,'diff':changes},ensure_ascii=False,separators=(',',':'))+'\n')
  r.update({'dry_run':dry,'imported':not dry,'changes':changes});return r
 except (OSError,ValueError,TypeError) as e:return {'ok':False,'problems':['파일 오류: '+str(e)]}
