def test(run,kit):
 import os,json
 os.makedirs('data',exist_ok=True);p='data/customer_history.json'
 with open(p,'w') as f:json.dump({'last_seq':2,'settlements':[{'seq':1,'buyer_id':'b','sku':'S','grade':'C','amount':1},{'seq':3,'buyer_id':'x','sku':'T','grade':'B','amount':2}]},f)
 x=run({},kit);assert x['removed_seqs']==[1] and x['after']==1
 os.remove(p)
