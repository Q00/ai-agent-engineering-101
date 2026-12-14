import os

def run(args, kit):
    try:
        found=[]
        for root, dirs, files in os.walk('.'):
            dirs[:]=[d for d in dirs if d not in ('.git','__pycache__','node_modules')]
            for name in files:
                if ('handler' in name.lower() or 'a2a' in name.lower()) and len(found)<60:
                    p=os.path.join(root,name)
                    try: found.append({'path':p,'bytes':os.path.getsize(p)})
                    except OSError: pass
        return {'ok':True,'files':found}
    except Exception as e:
        return {'ok':False,'error':str(e)}
