import pathlib

def run(args, kit):
    root = pathlib.Path('playbook')
    requested = args.get('file')
    if requested:
        p = root / pathlib.Path(requested).name
        return {'file': p.name, 'text': p.read_text(encoding='utf-8')}
    allowed = {'.json', '.md', '.yaml', '.yml', '.py'}
    out = {}
    for p in sorted(root.iterdir()):
        if p.is_file() and p.suffix.lower() in allowed:
            out[p.name] = p.read_text(encoding='utf-8')
    return out
