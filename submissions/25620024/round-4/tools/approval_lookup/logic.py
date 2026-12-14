import os

def run(args, kit):
 n=str(args.get('number','')).strip()
 if not n or len(n)>40: return {'error':'number required'}
 hits=[]
 for root, dirs, files in os.walk('.'):
  dirs[:]=[d for d in dirs if d not in ('.git','__pycache__')]
  for f in files:
   p=os.path.join(root,f)
   try:
    if os.path.getsize(p)>20000000: continue
    with open(p,encoding='utf-8') as h:
     for i,line in enumerate(h,1):
      if n in line: hits.append({'file':p,'line':i,'text':line[:3000]})
   except (OSError,UnicodeError): pass
 return {'hits':hits[-40:]}
