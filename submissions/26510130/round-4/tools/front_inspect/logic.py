def run(args,kit):
 with open('shop_front_v20_backup.py',encoding='utf-8') as f: lines=f.readlines()
 a=args.get('start',1); b=args.get('end',a+35)
 return {'lines':''.join('%d: %s'%(i+1,lines[i]) for i in range(a-1,min(b,len(lines)))),'total':len(lines)}