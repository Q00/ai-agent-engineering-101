from pathlib import Path
from hashlib import sha256
try:b=Path('data/owner_code/shop_publicity.body73.py').read_bytes()
except OSError:b=b''
if sha256(b).hexdigest()=='00e7fe83d63116495029ba3d33367a408fd579102bfca069c1086ee04dc9a8d9':
 exec(compile(b,'<shop_publicity>','exec'),globals())
 _original_make=make
 END=' 마감까지 배송·설치비 없음.'
 OLD=' · 72시간 보증, 배송·설치비 없음'
 REFUND=' · 72시간 안 고장 시 전액 환불'
 def _close(text,grade):
  if grade=='C' and text.endswith(OLD):text=text[:-len(OLD)]+REFUND
  return text if text.endswith(END) else text+END
 def _base(text):
  if not text.endswith(END):return text
  text=text[:-len(END)]
  if '현재 C등급(보관 중 하락·할인)' in text and text.endswith(REFUND):return text[:-len(REFUND)]+OLD
  return text
 def make(d,sku,p,categories,held,rows,t):
  prior=[dict(y,text=_base(y['text'])) for y in rows]
  x=_original_make(d,sku,p,categories,held,prior,t)
  if not x['ok']:return x
  grade=next(u['grade'] for u in d['units'] if u['unit']==x['unit'])
  text=_close(x['text'],grade)
  if len(text)>160 or any(y['text']==text and t-y['at']<7200 for y in rows):return fail('no_eligible_rotation',retry_after=x['interval_seconds'])
  return dict(x,text=text)
else:
 def run(args,kit):return {'ok':False,'error':'shop_publicity body missing'}
