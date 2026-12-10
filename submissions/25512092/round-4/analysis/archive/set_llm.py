"""Set agent.json llm. usage: set_llm.py <round-4 dir> shim|market"""
import json, sys
p = sys.argv[1] + '/agent.json'
d = json.load(open(p, encoding='utf-8'))
d['llm'] = {'base': 'http://127.0.0.1:8900/v1', 'model': 'claude-shim'} if sys.argv[2] == 'shim' else {'base': 'market'}
open(p, 'w', encoding='utf-8').write(json.dumps(d, ensure_ascii=False, indent=2) + '\n')
print('llm =', d['llm'])
