def test(run,kit):
    from pathlib import Path
    p=Path('data/merchant_switch.py');src=p.read_text(encoding='utf-8')
    out=run({'fixture':src,'mode':'apply'},kit)
    assert out['ok'] and out['isolated_checks']==7 and not out['applied']
    assert p.read_text(encoding='utf-8')==src
