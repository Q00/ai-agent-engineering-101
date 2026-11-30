from pathlib import Path

def run(args,kit):
 s=Path('tools/customer_handler/logic.py').read_text(); t=Path('tools/customer_handler/test.py').read_text()
 a=s.index('  buy=not re.search('); b=s.index('\n  if buy:',a)
 s=s[:a]+'''  grade=re.findall(r'([ABC])\\s*등급',t,re.I)
  amount=re.findall(r'(\\d[\\d,]*)\\s*(?:원|크레딧)',t)
  hours=re.findall(r'(\\d+(?:\\.\\d+)?)\\s*시간',t)
  bad=re.search(r'안팎|사이즈|크기|신선|fresh|제외|말고|빼고|않|아니|마세요|등급만|안\\s*(?:할|사|구매)|하지 않|구매하지|짧|대체|냉동',t,re.I)
  buy=not bad and len(C)==1 and '결제서' in t and re.search('부탁|보내|발급',t)
  def meets(u):
   if len(grade)>1 or len(amount)>1 or len(hours)>1:return False
   if grade and u.get('grade')!=grade[0].upper():return False
   if amount:
    m=re.search(r'(\\d[\\d,]*)\\s*(?:원|크레딧)\\s*(이하|미만|이상|초과)?',t); n=int(amount[0].replace(',','')); p=price(u); op=m.group(2)
    if not (p<=n if op=='이하' else p<n if op=='미만' else p>=n if op=='이상' else p>n if op=='초과' else p==n):return False
   if hours:
    m=re.search(r'(\\d+(?:\\.\\d+)?)\\s*시간\\s*(이하|미만|이상|초과)',t)
    if not m or not isinstance(u.get('expires_at'),(int,float)):return False
    h=(u['expires_at']-now)/3600; n=float(hours[0]); op=m.group(2)
    if not (h<=n if op=='이하' else h<n if op=='미만' else h>=n if op=='이상' else h>n):return False
   return True''' + s[b:]
 s=s.replace("if u.get('sku') not in C or not uid", "if not meets(u) or u.get('sku') not in C or not uid",1)
 Path('test_handler_choice_logic.py').write_text(s);Path('test_handler_choice_test.py').write_text(t)
 return {'ok':True,'length':len(s)}
