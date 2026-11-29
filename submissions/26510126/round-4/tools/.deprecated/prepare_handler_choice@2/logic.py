from pathlib import Path


def run(args, kit):
    source = Path('tools/customer_handler/logic.py').read_text(encoding='utf-8')
    anchor = ' requested={u.get(\'sku\') for u in named}\n'
    insert = ''' small_snack = bool(re.search(r'(?:사탕|과자|캔디|간식)', matchtext) and re.search(r'소량|낱개', matchtext) and not explicit)
 if small_snack:
  snack_name = re.compile(r'사탕|과자|캔디')
  package = re.compile(r'(?<![0-9.])(\\d+(?:\\.\\d+)?)\\s*g\\b(?:\\s*[x×*]\\s*(\\d+))?', re.I)
  alternatives = []
  for unit in units:
   name = str(unit.get('name',''))
   weight = package.search(name)
   if not snack_name.search(name) or not weight or float(weight[1]) * int(weight[2] or 1) > 100:
    continue
   if any(word in name for word in excluded) or (re.search(r'다른\\s*(?:간식|사탕|과자)', matchtext) and any(len(word) >= 3 and word in name for word in re.findall(r'전에\\s+([가-힣]+)', matchtext))):
    continue
   alternatives.append(unit)
  if not re.search(r'(?:이나|또는|혹은)\\s*다른', matchtext):
   named = alternatives
  else:
   named = [unit for unit in named if unit not in alternatives] + alternatives
'''
    changes = [
        (anchor, insert + anchor),
        ("|필요\\s*없|알려주세요)'", "|필요\\s*없)'"),
        ("('' if approx else '|소량')", "('' if approx or small_snack else '|소량')"),
        ("if '다른' in text and not explicit", "if '다른' in text and not small_snack and not explicit"),
        ("(len(requested)!=1 and not choice)", "(len(requested)!=1 and not choice and not (small_snack and named))"),
    ]
    for previous, replacement in changes:
        if source.count(previous) != 1:
            return {'ok': False, 'anchor': previous}
        source = source.replace(previous, replacement, 1)
    compile(source, 'candidate', 'exec')
    Path('test_handler_choice_logic.py').write_text(source, encoding='utf-8')
    test_source = Path('tools/customer_handler/test.py').read_text(encoding='utf-8')
    test_source = test_source.replace('counts=[[0,0],[0,0]]', "labels.update({59:['G5719481c','G4896d826'],60:['Gfd644e44'],88:['G4896d826'],89:['G4896d826']})\n counts=[[0,0],[0,0]]\n below=[0,0]\n target={}")
    test_source = test_source.replace("floor=math.ceil((u['cost']+210)/.99)", "floor=math.ceil((u['cost']+210)/.99)\n     below[j]+=int(p['price']<floor)\n     if j==1 and i in (59,60,88,89):target[i]=(p['item'],p['price'])")
    test_source = test_source.replace('assert counts[1][1]==0 and counts[1][0]>=1 and counts[1][0]>=counts[0][0]', "print('below floor',below,'target results',target)\n  assert counts[1][1]==0 and counts[1][0]>=12 and counts[1][0]>=counts[0][0] and below[1]==0\n  assert target.get(89, (None,))[0]=='G4896d826'")
    compile(test_source, 'candidate_test', 'exec')
    Path('test_handler_choice_test.py').write_text(test_source, encoding='utf-8')
    return {'ok': True, 'logic_chars': len(source), 'test_chars': len(test_source)}
