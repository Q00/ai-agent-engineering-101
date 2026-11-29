from pathlib import Path
def run(args,kit):
 p=Path('test_pizza_label.txt' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:p.write_text(' labels_by_text={\n }',encoding='utf-8')
 s=p.read_text(encoding='utf-8');needle=' labels_by_text={'
 assert needle in s
 s=s.replace(needle,needle+"\n  '피자알볼로 사각피자 3팩(Gd0f87f7d)이나 통밀당 시카고 씬피자 3팩(G440646f0)':['Gd0f87f7d','G440646f0'],",1)
 p.write_text(s,encoding='utf-8');return {'ok':True}
