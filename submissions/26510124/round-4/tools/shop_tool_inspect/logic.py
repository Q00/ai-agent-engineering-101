from pathlib import Path

def run(a,k):
 p=Path(a.get('path',''))
 if p.is_absolute() or '..' in p.parts:return {'error':'path'}
 try:
  s=p.read_text(); start=max(0,int(a.get('start',0))); length=min(5000,max(0,int(a.get('length',4000))));return {'text':s[start:start+length],'total':len(s)}
 except Exception as e:return {'error':str(e)}
