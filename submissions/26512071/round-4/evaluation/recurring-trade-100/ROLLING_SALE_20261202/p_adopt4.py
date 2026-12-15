from pathlib import Path
p = Path('adopt.py'); s = p.read_text(encoding='utf-8')
a = "    JOURNAL = HERE / 'journal_code_r3.json'\n"
n = a + """if os.environ.get('ROLLING_ROUND') == '4':      # round 4: held floor = goods + gas (storage sunk) + promo-post RPC
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', 'b7dcd1ed1733'),
             D / 'decision_transport_launch.py': (HERE / 'staged/decision_transport_launch.py', '6baaa8c0ee5b')}
    JOURNAL = HERE / 'journal_code_r4.json'
"""
assert s.count(a) == 1; s = s.replace(a, n)
s = s.replace("{'2': 'preserved_r1', '3': 'preserved_r2'}", "{'2': 'preserved_r1', '3': 'preserved_r2', '4': 'preserved_r3'}")
open('adopt.py', 'w', encoding='utf-8', newline='\n').write(s); print('ok')
