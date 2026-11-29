import os,json

def run(args,kit):
 out=[]
 for root,dirs,files in os.walk('.'):
  dirs[:]=[d for d in dirs if d not in ('.git','__pycache__')]
  for f in files:
   p=os.path.join(root,f)
   if ('customer_handler' in p or 'forge' in f or 'replay' in f) and len(out)<150: out.append(p)
 return {'paths':out}
