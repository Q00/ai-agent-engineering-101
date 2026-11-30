from pathlib import Path

def run(args,kit):
 p=Path('test_o31_named_scratch.py' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text("  return {'reply':('\\n'.join(info(u) for u in R[:5]) if R else '말씀하신 품목은 없습니다.')+' 보관·포장 상태와 예약 가능 여부는 확인하지 않았습니다.','state':'completed'}")
 s=p.read_text(); old="  return {'reply':('\\n'.join(info(u) for u in R[:5]) if R else '말씀하신 품목은 없습니다.')+' 보관·포장 상태와 예약 가능 여부는 확인하지 않았습니다.','state':'completed'}"
 new="""  labels={'치약':('치약',),'세탁세제':('세탁세제',),'계란':('계란','달걀'),'티슈':('티슈',),'면봉':('면봉',),'즉석조리식품':('즉석조리식품',),'육류':('가공육',)}
  asked=[(k,v) for k,v in labels.items() if k in t]
  if asked:
   out=[]
   for k,vs in asked:
    matches=[u for u in available if price(u) is not None and any(v in u.get('name','') or v in u.get('category','').split('>')[-1] for v in vs)]
    seen=set()
    for u in matches:
     key=(u.get('sku'),u.get('grade'))
     if key not in seen:out.append(info(u));seen.add(key)
    if not seen:out.append(k+'은(는) 없습니다.')
   return {'reply':'\\n'.join(out)+' 보관·포장 상태는 확인하지 않았습니다.','state':'completed'}
"""+old
 assert old in s;s=s.replace(old,new);p.write_text(s);return {'bytes':len(s.encode())}
