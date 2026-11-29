from pathlib import Path

def run(args, kit):
 p=Path('test_notes.md' if kit.testing else 'notes.md')
 text=args['text']
 with p.open('a',encoding='utf-8') as f: f.write('\n'+text+'\n')
 return {'file':str(p),'appended':text}
