import os,time
def run(args,kit):
 paths=['tools/customer_handler/logic.py','tools/customer_handler/permission.yml','tools/.deprecated/customer_handler@79/logic.py']
 return {'now':time.time(),'files':{p:{'mtime':os.stat(p).st_mtime,'age_seconds':time.time()-os.stat(p).st_mtime} for p in paths if os.path.exists(p)}}
