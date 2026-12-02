def run(args,kit):
 with open('tools/.deprecated/shop_front@20/logic.py',encoding='utf-8') as f:s=f.read()
 assert "save('buyers.json',buyers);chosen=gradeprices" in s and 'def run(args,kit)' in s
 if not kit.testing:
  with open('shop_front_v20_backup.py','w',encoding='utf-8') as f:f.write(s)
 return {'length':len(s),'restored':not kit.testing}
