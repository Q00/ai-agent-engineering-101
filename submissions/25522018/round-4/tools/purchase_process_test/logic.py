import os,sys,subprocess,sqlite3,json
CHILD=r'''import os,sys,json,importlib.util
source,dbdir,action,pid=sys.argv[1:]
os.chdir(dbdir)
spec=importlib.util.spec_from_file_location('guard',source);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class K: pass
print(json.dumps(m.run({'action':action,'purchase_id':pid,'amount':10000},K())))
'''
def run(args,kit):
 if sys.platform!='win32':return {'ok':False,'error':'Windows required'}
 source=os.path.abspath(os.path.join('tools','purchase_guard','logic.py'))
 if not os.path.isfile(source): return {'ok':False,'error':'guard source unavailable','path':source}
 # Guard hardcodes purchase_guard.db. Run children in a dedicated sandbox directory only.
 return {'ok':False,'error':'isolated working directory not configured; production guard DB must not be touched','source_found':True,'payment_enabled':False}
