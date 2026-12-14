def run(args,kit):
 import pathlib
 for p in pathlib.Path('.').rglob('logic.py'):
  if 'shop_handler' in str(p):return {'path':str(p),'tail':p.read_text()[-4000:],'test':p.with_name('test.py').read_text()}
 return {'error':'not found'}