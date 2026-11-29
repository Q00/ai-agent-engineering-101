from pathlib import Path

def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text(encoding='utf-8');old="with open('prices.json',encoding='utf-8') as f:prices=json.load(f)";new="with open('test_prices.json' if kit.testing else 'prices.json',encoding='utf-8') as f:prices=json.load(f)";assert old in s;p.write_text(s.replace(old,new),encoding='utf-8')
 p=Path('test_handler_choice_test.py');s=p.read_text(encoding='utf-8');old=" orig=httpx.get";new=" Path('test_prices.json').write_text(Path('prices.json').read_text(encoding='utf-8'),encoding='utf-8')\n orig=httpx.get";assert old in s;p.write_text(s.replace(old,new),encoding='utf-8');return {'ok':True}
