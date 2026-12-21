import sqlite3
def run(args,kit):
 db=sqlite3.connect('file:data/intel.db?mode=ro',uri=True)
 try:
  rows=[]
  for sku in args.get('skus',[])[:20]:
   for grade,median in db.execute('SELECT grade,median FROM sku_prices WHERE sku=? ORDER BY grade',(sku,)):
    rows.append({'sku':sku,'grade':grade,'median':median})
  return {'prices':rows}
 finally: db.close()
