import os
def run(args,kit):
 out=[]
 for root,dirs,files in os.walk('.'):
  dirs[:]=[d for d in dirs if d not in ('.git','__pycache__')]
  for f in files:
   if 'merchant' in f.lower() or ('merchant' in root.lower() and f.endswith('.py')):out.append([os.path.join(root,f),os.path.getsize(os.path.join(root,f))])
 return out
