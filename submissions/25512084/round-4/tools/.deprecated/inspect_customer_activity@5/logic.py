import json,time,re,collections

def clean(x):
 return re.sub(r'(?i)bearer\s+[^\s,;]+|eyJ[\w-]+\.[\w-]+\.[\w-]+|0x[a-f\d]{40,}','[redacted]',str(x or '')[:500])

def run(args,kit):
 rows=[]; bad=0; sources={}
 for path,source in [('logs/talk.jsonl','talk'),('logs/customer_activity.jsonl','legacy')]:
  n=0
  try:
   with open(path,encoding='utf8') as f:
    for line in f:
     try:
      r=json.loads(line)
      if not isinstance(r,dict): continue
      ts=float(r.get('ts',r.get('timestamp',r.get('time',0))) or 0)
      text=clean(r.get('text',r.get('request',''))); reply=clean(r.get('reply','')); sender=str(r.get('from') or '')
      if not text and not reply: continue
      if re.search(r'자가\s*진단|자체\s*테스트|self.?test|diagnostic|진단용',text+' '+sender,re.I): origin='self_test_explicit'
      elif sender: origin='possible_customer_unverified'
      else: origin='unknown'
      flags=[]
      negative=bool(re.search(r'결제서.{0,20}(필요\s*없|부탁드리지|발급하지|만들지\s*마|요청하지\s*않)',text))
      buy=bool(re.search(r'(결제서|checkout)',text,re.I)) and not negative
      if re.search(r'재고가 없습니다|품절|조건에 맞는 재고가 없',reply): flags.append('unmet_demand_or_stockout_candidate')
      if negative and re.search(r'가격|기한|등급',text) and not re.search(r'\d[\d,]*\s*크레딧',reply): flags.append('requested_info_missing_candidate')
      if buy and not re.search(r'결제서를 함께|결제서.{0,10}발급|checkout_jwt',reply,re.I): flags.append('checkout_not_observed_candidate')
      if negative and re.search(r'결제서를 함께|결제서.{0,10}발급',reply): flags.append('unwanted_checkout_candidate')
      rows.append({'timestamp':ts,'age_seconds':max(0,int(time.time()-ts)) if ts else None,'source':source,'origin':origin,'task_id':r.get('task_id',r.get('task')),'request':text,'reply':reply,'matched_sku':r.get('matched_sku',r.get('SKU')),'offered_price':r.get('offered_price',r.get('price')),'outcome':r.get('outcome'),'flags':flags}); n+=1
     except (ValueError,TypeError,json.JSONDecodeError): bad+=1
  except FileNotFoundError: pass
  sources[source]=n
 rows.sort(key=lambda r:r['timestamp'],reverse=True)
 limit=max(1,min(int(args.get('limit',30)),100)); summary=collections.Counter()
 for r in rows:
  if r['source']=='talk' and r['origin']!='self_test_explicit': summary.update(r['flags'])
 return {'count':min(limit,len(rows)),'records':rows[:limit],'source_counts':sources,'talk_candidate_counts':dict(summary),'malformed_lines':bad,'note':'발신명은 검증되지 않았으며 무명은 자가 테스트로 단정하지 않습니다. 대화 응답 기반 후보일 뿐 실제 발급·품절·결제·정산 확정이 아닙니다. 과거 대화는 현재 재고·수요가 아닙니다.'}
