import time

def test(run,kit):
 calc=run.__globals__['calc_price']
 floor,price,clearance=calc({'grade':'A','cost':1000},2000,[],0,time.time(),100)
 assert clearance is False
 assert price >= floor > 0
 return {'ok':True,'floor':floor,'price':price}