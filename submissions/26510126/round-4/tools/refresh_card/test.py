import json
from pathlib import Path

def test(run,kit):
 p=Path('card.json')
 old=p.read_text(encoding='utf-8') if p.exists() else None
 if old is None:
  p.write_text('{}',encoding='utf-8')
 try:
  r=run({},kit)
  assert '안전 점검' not in r['description']
  assert '서명된 결제서' in r['description']
 finally:
  if old is not None:
   p.write_text(old,encoding='utf-8')
