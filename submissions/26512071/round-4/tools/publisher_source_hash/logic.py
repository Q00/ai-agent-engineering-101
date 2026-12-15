import hashlib
def run(args,kit):
 with open('tools/publish_shop_card/logic.py','rb') as f: return {'sha256':hashlib.sha256(f.read()).hexdigest()}
