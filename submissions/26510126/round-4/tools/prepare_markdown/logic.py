from pathlib import Path


def run(args, kit):
    folder = Path('tools/customer_handler')
    logic = (folder / 'logic.py').read_text(encoding='utf-8')
    test = (folder / 'test.py').read_text(encoding='utf-8')
    old_price = '  discounts=prices.get(\'_urgent_units\',{});d=discounts.get(u.get(\'unit\')) if isinstance(discounts,dict) else None\n  if isinstance(d,int) and d>math.ceil(210/.99) and isinstance(u.get(\'expires_at\'),(int,float)) and 0<u[\'expires_at\']-now<5400:return max(d,floor)'
    new_price = '  discount=urgent_price(u)\n  if discount is not None:return discount'
    helper = ''' def urgent_price(u):
  discounts=prices.get('_urgent_units',{})
  discount=discounts.get(u.get('unit')) if isinstance(discounts,dict) else None
  expiry=u.get('expires_at')
  if type(discount) is int and discount*99>21000 and isinstance(expiry,(int,float)) and 0<expiry-now<5400:
   return discount
  return None
'''
    logic_edits = [(' def price(u):\n', helper+' def price(u):\n'), (old_price,new_price), ("if p<math.ceil((u['cost']+210)/.99):continue", "if p<math.ceil((u['cost']+210)/.99) and p!=urgent_price(u):continue")]
    test_edits = [("      if j==1 and p['price']<fl:below+=1", "      expiry=u.get('expires_at');discounts=json.loads(Path('test_prices.json').read_text(encoding='utf-8')).get('_urgent_units',{})\n      markdown=type(p['price']) is int and p['price']*99>21000 and isinstance(expiry,(int,float)) and 0<expiry-time.time()<5400 and isinstance(discounts,dict) and discounts.get(u['unit'])==p['price']\n      if j==1 and p['price']<fl and not markdown:below+=1"), ("and p['price']>=fl and", "and (p['price']>=fl or markdown) and")]
    for old, new in logic_edits:
        if logic.count(old) != 1:
            raise ValueError('현행 핸들러 가격 구문 불일치: '+old.splitlines()[0])
        logic = logic.replace(old,new,1)
    for old, new in test_edits:
        if test.count(old) != 1:
            raise ValueError('현행 재현 시험 가격 구문 불일치: '+old.splitlines()[0])
        test = test.replace(old,new,1)
    compile(logic,'candidate_logic','exec')
    compile(test,'candidate_test','exec')
    files = {'test_handler_choice_logic.py':logic, 'test_handler_choice_test.py':test}
    if not kit.testing:
        for name, source in files.items():
            Path(name).write_text(source,encoding='utf-8')
    return {'ok':True,'files':list(files),'written':not kit.testing}
