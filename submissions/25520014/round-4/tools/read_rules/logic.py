from pathlib import Path

def run(args, kit):
    p = Path('rules.md')
    return {'text': p.read_text(encoding='utf-8') if p.exists() else '', 'exists': p.exists()}
