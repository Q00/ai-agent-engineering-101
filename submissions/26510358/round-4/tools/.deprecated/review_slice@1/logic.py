from pathlib import Path
import json

def source_paths():
 root=Path.cwd()
 for p in root.glob('**/logic.py'):
  if 'a2a_handler' in p.parent.name: yield p

def run(a,k):
 try:
  if a.get('mode')=='benchmark':
   d=json.loads(Path('benchmark.json').read_text());return {'ok':True,'at':d.get('at'),'gaps':d.get('gaps',[])[:3]}
  if a.get('mode')!='handler':return {'ok':False,'error':'mode'}
  p=next(source_paths(),None)
  if p is None:return {'ok':False,'error':'handler source not exposed in workspace'}
  s=(p.with_name('test.py') if a.get('test') else p).read_text();i=max(0,int(a.get('start',0)));n=min(1100,max(1,int(a.get('limit',1100))));return {'ok':True,'start':i,'next':min(i+n,len(s)),'length':len(s),'text':s[i:i+n]}
 except (OSError,ValueError,TypeError) as e:return {'ok':False,'error':str(e)[:160]}
