"""Repair the two string literals patch_kit_system.py broke (real newlines inside '...'); kept as evidence."""
from pathlib import Path
R = Path(__file__).resolve().parents[2]
fixes = {
    R / 'customer_desk.py': ("'CUSTOMER DESK TURN\n' + PROMPT + '\n\n' + body",
                             r"'CUSTOMER DESK TURN\n' + PROMPT + '\n\n' + body"),
    R / 'market_runtime.py': ("kit.WORLD + '\n\n' + kit.FORMAT", r"kit.WORLD + '\n\n' + kit.FORMAT"),
}
for p, (bad, good) in fixes.items():
    s = p.read_text(encoding='utf-8')
    assert s.count(bad) == 1, p
    p.write_text(s.replace(bad, good), encoding='utf-8')
print('fixed')
