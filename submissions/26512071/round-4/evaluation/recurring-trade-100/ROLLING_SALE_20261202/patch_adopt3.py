from pathlib import Path
p = Path('adopt.py'); s = p.read_text(encoding='utf-8')
a = "    JOURNAL = HERE / 'journal_code_r2.json'\n"
n = a + """if os.environ.get('ROLLING_ROUND') == '3':      # round 3: stock offers, several units per SKU, stock-select RPC
    FILES = {SALE / 'sale_service.py': (HERE / 'staged/sale_service.py', '48288558f046'),
             SALE / 'sale_native.py': (HERE / 'staged/sale_native.py', 'dbea66070e37'),
             SALE / 'test_sale_native.py': (HERE / 'staged/test_sale_native.py', 'PRE_TSN'),
             D / 'decision_transport_launch.py': (HERE / 'staged/decision_transport_launch.py', 'a193dfbf7bebcd55')}
    JOURNAL = HERE / 'journal_code_r3.json'
"""
assert s.count(a) == 1; s = s.replace(a, n)
s = s.replace("p.write_bytes((HERE / ('preserved_r1' if os.environ.get('ROLLING_ROUND') == '2' else 'preserved') / names[p.name]).read_bytes())",
              "p.write_bytes((HERE / {'2': 'preserved_r1', '3': 'preserved_r2'}.get(os.environ.get('ROLLING_ROUND'), 'preserved') / names[p.name]).read_bytes())")
s = s.replace("'test_clearance_start.py': 'test_clearance_start.py'}", "'test_clearance_start.py': 'test_clearance_start.py', 'test_sale_native.py': 'test_sale_native.py', 'decision_transport_launch.py': 'decision_transport_launch.py'}")
open('adopt.py', 'w', encoding='utf-8', newline='\n').write(s); print('ok')
