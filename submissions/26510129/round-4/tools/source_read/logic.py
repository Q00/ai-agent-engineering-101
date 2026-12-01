from pathlib import Path
def run(args,kit):
 name=str(args.get('tool',''));f=str(args.get('file','logic.py'))
 assert name.replace('_','').isalnum() and f in ('logic.py','test.py','permission.yml')
 s=(Path('tools')/name/f).read_text(encoding='utf8');a=int(args.get('start',0))
 return {'length':len(s),'text':s[a:int(args.get('end',a+2500))]}