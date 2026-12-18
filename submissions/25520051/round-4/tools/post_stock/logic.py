from pathlib import Path
def run(args,kit):
 p=Path('tools/.deprecated/post_stock@8/logic.py')
 s=p.read_text(encoding='utf-8')
 s=s.replace("x['name'][:24]", "x['name']")
 s=s.replace("lk=old if old and old.get('day')==day and any(x['name']==old.get('name') for x in cand) else ({'day':day,'sku':byname[cand[day%len(cand)]['name']]['sku'],'name':cand[day%len(cand)]['name']} if cand else None)","lk=None")
 s=s.replace('회원(우리 가게에서 사신 분) 재구매 10%. 상품명과 함께 결제서를 부탁하시면 바로 드려요.','상품명과 함께 문의해 주세요.')
 s=s.replace('단골(재구매) 10% 할인, 결제서에 실제 등급과 기한.','결제서에 실제 등급과 기한 안내.')
 s=s.replace("{'id':'member','name':'단골 10% 할인','tags':['할인'],'description':'우리 가게에서 사신 적이 있으면 재구매 때 10% 할인합니다.'},",'')
 s=s.replace("[:600]",'').replace("desc[:400]","desc")
 ns={};exec(compile(s,str(p),'exec'),ns);return ns['run'](args,kit)
