import json

def run(args,kit):
 rows=[('G08f8a849','새청무 쌀 5kg',['쌀','새청무','햅쌀'],3,{'A':18300,'B':17900,'C':15300},0),('G0467ce40','씻어나온쌀 5kg',['씻어나온쌀'],1,{'A':18500,'B':16000,'C':13300},0),('G2b27288a','현미 2kg',['현미'],2,{'A':7200,'B':6800},0),('G180066f2','칼국수 3인세트',['칼국수'],2,{'A':7200,'B':6200},0),('G31c40343','지리멸치 150g x 2봉',['지리멸치','멸치'],1,{'A':7400,'B':6900},0),('Ge7c7a1f6','크리넥스 3겹 24롤',['크리넥스','화장지','휴지'],2,{'A':19900},0),('G6e208aec','삼겹살 구이용 500g',['삼겹살'],1,{'A':11400,'B':8400},0),('G5e1cf31d','후디스 그릭요거트 400g x 2',['후디스','그릭요거트','요거트'],2,{'A':8900,'B':7900},62),('Gab7c8b3d','한계란 20구',['계란','달걀','한계란'],2,{'A':8900,'B':7500},62),('Ge0830546','맛있는우유GT 흰우유 200mL x 24',['맛있는우유','우유'],1,{'A':13300},77)]
 p=[]
 for sku,short,words,target,prices,h in rows:
  p.append(dict(sku=sku,short=short,words=words,target=target,price=prices,min_hours=h,max_cost={g:int(v*.99-210-max(800,v*.1)) for g,v in prices.items()},warranty_hours=72 if sku=='Ge7c7a1f6' else 0))
 if not kit.testing:
  with open('plan.json','w',encoding='utf8') as f: json.dump(p,f,ensure_ascii=False,indent=2)
 return {'products':p}
