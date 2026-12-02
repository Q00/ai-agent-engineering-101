def run(args,kit):
 with open('tools/shop_front_v26_saved.py',encoding='utf-8') as f:s=f.read()
 s=s.replace("   if task_id and not (sku or acceptable or any(w in text for w in words) or __import__('re').search(r'G[0-9a-f]{8}',text)):","   if task_id:")
 ns={};exec(compile(s,'shop_front_v26_saved.py','exec'),ns);return ns['run'](args,kit)
