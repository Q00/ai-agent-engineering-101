import os,shutil
def run(args,kit):
 os.makedirs('data',exist_ok=True)
 shutil.copyfile('tools/merchant_agent/logic.py','data/merchant_v69_backup.py')
 return {'ok':True}
