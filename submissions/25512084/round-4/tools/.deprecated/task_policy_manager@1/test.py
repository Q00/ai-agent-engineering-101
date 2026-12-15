def test(run,kit):
 import tempfile,os
 old=os.getcwd();os.makedirs('data',exist_ok=True)
 with tempfile.TemporaryDirectory(dir=os.path.abspath('data')) as d:
  os.chdir(d)
  try:
   run({'mode':'policy','text':'기존 제한 보존'},kit)
   run({'mode':'add','id':'a','title':'판매','criteria':'정산 확인','priority':1},kit)
   run({'mode':'progress','id':'a','detail':'확인 중'},kit)
   x=run({'mode':'review'},kit);assert x['policies'][0]['text']=='기존 제한 보존' and x['open_tasks'][0]['history'][0]['detail']=='확인 중'
   try:run({'mode':'complete','id':'a'},kit);assert False
   except ValueError:pass
   run({'mode':'complete','id':'a','detail':'정산 1건 확인'},kit);assert not run({'mode':'review'},kit)['open_tasks']
  finally:os.chdir(old)
 return True