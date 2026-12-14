import os

def run(a,k):
 p=a.get('path','.')
 if os.path.isdir(p):return {'path':p,'files':os.listdir(p)}
 with open(p,'r',encoding='utf-8') as f:s=f.read()
 o=int(a.get('offset',0));n=min(int(a.get('length',4000)),6000)
 return {'length':len(s),'text':s[o:o+n]}
