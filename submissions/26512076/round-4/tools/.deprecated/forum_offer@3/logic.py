import httpx
REVISION='buyer-thread-offer-v1'
def run(a,k):
 if a.get('op')=='revision':return {'revision':REVISION}
 if k.testing:return {'matches':[]}
 return {'status':'no_new_match','sample':0}