import json,re,time,httpx
def run(args,kit):
 g={};exec(compile(open('tools/.deprecated/customer_service@83/logic.py',encoding='utf-8').read(),'cs83','exec'),g)
 return g['run'](args,kit)