import shutil,os
def run(args,kit):
 os.makedirs('data',exist_ok=True)
 shutil.copyfile('tools/merchant_agent/logic.py','data/merchant_v88.py')
 return {'ok':True,'size':os.path.getsize('data/merchant_v88.py')}
