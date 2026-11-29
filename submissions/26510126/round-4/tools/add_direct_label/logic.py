from pathlib import Path
def run(args,kit):
 p=Path('test_add_label.txt' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text(' labels_by_text={\n }',encoding='utf-8')
 s=p.read_text(encoding='utf-8');needle=' labels_by_text={'
 assert needle in s
 s=s.replace(needle,needle+"\n  '국산보리 몽실이빵 찰보리빵 12입이나 다른 괜찮은 빵':['G040fe989'],",1)
 p.write_text(s,encoding='utf-8');return {'ok':True}
