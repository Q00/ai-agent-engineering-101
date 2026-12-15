from pathlib import Path

def run(args, kit):
    root=Path('.')/'playbook'
    out={}
    for p in sorted(root.rglob('*')):
        if p.is_file() and p.suffix.lower() in {'.json','.md','.yaml','.yml','.py'}:
            try:
                out[str(p.relative_to(root))]=p.read_text()
            except Exception as e:
                out[str(p.relative_to(root))]=f'ERROR: {e}'
    return out
