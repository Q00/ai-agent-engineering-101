def test(run,kit):
 import os,tempfile,json
 with tempfile.TemporaryDirectory() as d:
  old=os.getcwd();os.chdir(d)
  try:
   r=run({},kit);assert r.get('error')=='our_urls.json 필요'
  finally:os.chdir(old)
