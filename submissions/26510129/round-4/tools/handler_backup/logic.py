from pathlib import Path
def run(args,kit):
 for part in ('logic','test'):
  src=Path('tools/shop_handler/'+part+'.py').read_text(encoding='utf8')
  Path('handler_v16_'+part+'.py').write_text(src,encoding='utf8')
 return {'ok':True}
