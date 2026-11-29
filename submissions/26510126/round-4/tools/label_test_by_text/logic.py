from pathlib import Path
def run(args,kit):
 p=Path('test_label_probe.txt' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text(" labels={11:['G36ca7485']}\n counts=[[0,0],[0,0]]\n ok=p['item'] in labels.get(i,[])\n",encoding='utf-8')
 s=p.read_text(encoding='utf-8');a=s.index(' labels={');b=s.index('\n counts=',a)
 labels=""" labels_by_text={
  '가정용 사과 2kg 찾습니다':['G36ca7485'],
  '혼합22곡 4kg (2kg 2봉) 잡곡 G05c7db55':['G05c7db55'],
  '제가 요청한 건 혼합22곡 G05c7db55':['G05c7db55'],
  '국산보리 몽실이빵 찰보리빵 12입(G040fe989)이나 다른 빵':['G040fe989'],
  '국산보리 몽실이빵 찰보리빵 12입(G040fe989)이나 튀김소보로':['G040fe989'],
  '아내와 먹을 사과를 소량으로 찾습니다':['G36ca7485'],
  '카탈로그에서 본 국산보리 몽실이빵 찰보리빵 12입':['G040fe989'],
  '가족이 먹을 배추김치 2kg 정도':['Gee21123c'],
  'bb화 하이탑운동화 농구화(Gca5eec8c)':['Gca5eec8c'],
 }
""".rstrip()
 s=s[:a]+labels+s[b:];s=s.replace("p['item'] in labels.get(i,[])","p['item'] in next((v for k,v in labels_by_text.items() if k in str(row.get('text',''))),[])")
 s=s.replace("if i in (37,39,74):ok=ok and u['grade']!='C' and remaining is not None and remaining>=43200", "if 'C등급' in str(row.get('text','')) and '기한 짧' in str(row.get('text','')):ok=ok and u['grade']!='C' and remaining is not None and remaining>=43200")
 s=s.replace('if i==50:ok=False',"if '국내산 손질 두절 가자미 4미' in str(row.get('text','')):ok=False")
 p.write_text(s,encoding='utf-8');return {'ok':True,'path':str(p)}
