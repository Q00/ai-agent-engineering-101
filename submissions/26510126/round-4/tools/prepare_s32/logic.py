from pathlib import Path

def run(args,kit):
 p=Path('tools/.deprecated/customer_handler@103/logic.py')
 if not p.exists(): return {'ok':False,'error':'v103 원본 없음','matches':[str(x) for x in Path('tools/.deprecated').glob('customer_handler@103*')]}
 source=p.read_text(encoding='utf-8')
 needle='    if not named and explicit:\n'
 if source.count(needle)!=1: return {'ok':False,'error':'분류 삽입 위치 불일치','count':source.count(needle)}
 insert="""    if not named and not explicit:
        categories = {'사탕': ('사탕', '캔디', '민트'), '캔디': ('사탕', '캔디', '민트'), '과자': ('과자', '스낵'), '빵': ('빵',), '생선': ('생선', '고등어', '가자미'), '고기': ('고기',), '음료': ('음료', '주스')}
        terms = set()
        for category, words in categories.items():
            if category in text:
                terms.update(words)
        options = [u for u in units if any(w in u.get('name', '') for w in terms) and not any(w in u.get('name', '') for w in excluded) and (not isinstance(u.get('expires_at'), (int, float)) or u['expires_at'] > now)]
        if options:
            return completed('보유 상품 안내입니다. 하나를 골라 주시면 조건과 예약 가능 여부를 확인하겠습니다.\\n' + '\\n'.join(info(u) for u in options[:12]) + unchecked)
"""
 Path('test_handler_choice_logic.py').write_text(source.replace(needle,insert+needle),encoding='utf-8')
 t=Path('tools/.deprecated/customer_handler@103/test.py')
 Path('test_handler_choice_test.py').write_text(t.read_text(encoding='utf-8'),encoding='utf-8')
 return {'ok':True,'source':str(p)}