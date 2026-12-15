from pathlib import Path
p = Path('promo.py'); s = p.read_text(encoding='utf-8')
a = '''def _runtime(svc):
    box = getattr(svc, 'box', None)
    hold = sys.modules.get('hold_maintenance')
    if box is None or hold is None or Path(hold.__file__).resolve() != (D / 'hold_maintenance.py').resolve():
        if getattr(svc, 'promo_fixture_runtime', None) is not None and Path(box.root).resolve() != ROOT.resolve():
            return svc.promo_fixture_runtime
        return None
    return hold._phase_for(box)'''
b = '''def _runtime(svc):
    box = getattr(svc, 'box', None)
    if box is None:
        return None
    if Path(box.root).resolve() != ROOT.resolve():          # fixture only: injected runtime, never on the real Root
        return getattr(svc, 'promo_fixture_runtime', None)
    hold = sys.modules.get('hold_maintenance')
    if hold is None or Path(hold.__file__).resolve() != (D / 'hold_maintenance.py').resolve():
        return None
    return hold._phase_for(box)'''
assert s.count(a) == 1; s = s.replace(a, b); open('promo.py', 'w', encoding='utf-8', newline='\n').write(s); print('ok')
