def test(run,kit):
 from logic import judge
 def p(prices,mins,shelf,kind='food'):
  return {'price':prices,'max_cost':{g:int(v*.99-210-max(800,v*.10)) for g,v in prices.items()},'min_hours':mins,'shelf_hours':shelf,'kind':kind}
 now=1000
 def unit(g,c,h):return {'grade':g,'cost':c,'expires_at':now+h*3600}
 yogurt=p({'A':8900,'B':7900},62,96)
 assert judge(yogurt,unit('A',7000,80),now)[0]
 assert not judge(yogurt,unit('B',5000,50),now)[0]
 rice=p({'A':18300,'B':17900,'C':15300},0,720)
 assert judge(rice,unit('C',9000,300),now)[0]
 brown=p({'A':7200,'B':6800},0,720)
 assert not judge(brown,unit('C',2000,300),now)[0]
 tissue=p({'A':19900},0,0,'goods')
 assert not judge(tissue,unit('A',18000,100),now)[0]
 assert run({},kit)=={'testing':True}
