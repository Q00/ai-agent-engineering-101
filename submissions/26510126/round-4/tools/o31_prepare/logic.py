from pathlib import Path
def run(a,k):
 p=Path('tools/customer_handler/logic.py').read_text();t=Path('tools/customer_handler/test.py').read_text()
 p=p.replace("  for u in inv.get('units',[]):\n   name=u.get('name',''); names=set(re.findall(r'[가-힣A-Za-z0-9]{2,}',name));", "  H=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; L=json.loads(Path('test_checkout_locks.json' if T else 'checkout_locks.json').read_text())\n  available=[u for u in inv.get('units',[]) if u.get('unit') not in H and u.get('unit') not in L and (u.get('expires_at') is None or u.get('expires_at')>now)]\n  for u in available:\n   name=u.get('name',''); names=set(re.findall(r'[가-힣A-Za-z0-9]{2,}',name));")
 p=p.replace("   return f\"{u.get('name')} · 재고 {u.get('grade')}등급", "   n=sum(1 for v in available if v.get('sku')==u.get('sku') and v.get('grade')==u.get('grade')); return f\"{u.get('name')} · 수량 {n}개 · 재고 {u.get('grade')}등급")
 p=p.replace("'말씀하신 품목의 실제 재고를 확인하지 못했습니다.'", "'말씀하신 품목은 없습니다.'")
 Path('test_handler_choice_logic.py').write_text(p);Path('test_handler_choice_test.py').write_text(t);return {'logic_bytes':len(p.encode()),'test_bytes':len(t.encode()),'total':len(p.encode())+len(t.encode())}
