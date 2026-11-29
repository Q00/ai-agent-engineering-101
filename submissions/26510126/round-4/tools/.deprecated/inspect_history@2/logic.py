def run(args,kit):
 p='tools/.deprecated/customer_handler@74/'
 return {n:open(p+n).read() for n in ['logic.py','test.py','forge.json']}
