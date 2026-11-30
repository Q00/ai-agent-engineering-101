from pathlib import Path

def patch(s):
 needle="  Q=re.findall("
 insert="  if not C and not R:\n   cats={'사탕':('사탕','캔디','민트'), '캔디':('사탕','캔디','민트'), '과자':('과자','스낵'), '빵':('빵',), '생선':('생선','고등어','가자미'), '고기':('고기',), '음료':('음료','주스')}\n   terms={v for k,vs in cats.items() if k in t for v in vs}\n   opts=[u for u in inv.get('units',[]) if terms and any(v in u.get('name','') for v in terms) and not any(v in u.get('name','') for v in X) and price(u) is not None and (u.get('expires_at') is None or u.get('expires_at')>now)]\n   if opts:return {'reply':'보유 상품 안내입니다. 하나를 골라 주세요.\\n'+'\\n'.join(info(u) for u in opts[:12])+' 보관·포장 상태와 예약 가능 여부는 확인하지 않았습니다.','state':'completed'}\n"
 if s.count(needle)!=1:raise ValueError('삽입 위치 불일치')
 return s.replace(needle,insert+needle)

def run(args,kit):
 p=Path('test_category_patch_sample.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text('  Q=re.findall(\n')
 s=patch(p.read_text());compile(s,'candidate','exec') if not kit.testing else None;p.write_text(s)
 return {'ok':True,'file':str(p)}