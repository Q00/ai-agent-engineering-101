import hashlib
def run(args,kit):
 if getattr(kit,'testing',False):return {'testing':True}
 with open('tools/kimchi_customer_checkout/logic.py','rb') as f:return {'sha256':hashlib.sha256(f.read()).hexdigest()}
