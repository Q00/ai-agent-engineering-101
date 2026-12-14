def run(args,kit):
 p='tools/shop_agent/'+('test.py' if args.get('test') else 'logic.py')
 with open(p,encoding='utf8') as f:lines=f.readlines()
 a=int(args.get('start',0));b=int(args.get('end',len(lines)))
 return {'lines':''.join(lines[a:b]),'total':len(lines)}
