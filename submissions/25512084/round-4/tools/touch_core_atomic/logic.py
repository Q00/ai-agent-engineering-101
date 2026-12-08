import os, py_compile, tempfile, shutil

def run(args, kit):
    p='data/merchant_core.py'
    src=open(p,encoding='utf-8').read()
    compile(src,p,'exec')
    bak=p+'.bak'
    shutil.copy2(p,bak)
    fd,tmp=tempfile.mkstemp(prefix='.merchant_core.',dir='data',text=True)
    with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(src);f.flush();os.fsync(f.fileno())
    os.replace(tmp,p)
    return {'ok':True,'size':len(src),'tail':src[-120:]}
