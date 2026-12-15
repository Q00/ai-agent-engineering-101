import shutil,os
def run(args,kit):
 src='tools/.deprecated/merchant_agent@69/logic.py';dst='data/merchant_v69_backup.py'
 assert os.path.getsize(src)>4000
 shutil.copyfile(src,dst)
 return {'restored':dst,'size':os.path.getsize(dst)}
