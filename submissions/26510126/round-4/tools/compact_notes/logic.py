from pathlib import Path

def run(args, kit):
 p=Path('test_notes.md' if kit.testing else 'notes.md')
 if not p.exists(): return {'error':'notes.md 없음'}
 old=p.read_text(encoding='utf-8')
 if 'text' in args:
  s=args['text']
  if len(s)>2500 or not all(x in s for x in ['O-18','O-19','v74','v79','다음']): return {'error':'필수 사항 누락 또는 2500자 초과'}
  p.write_text(s,encoding='utf-8')
 s=p.read_text(encoding='utf-8')
 return {'file':str(p),'before_chars':len(old),'chars':len(s),'text':s,'verified':len(s)<=3000}
