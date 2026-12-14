"""12-06 15:10: an f-string with a literal "{mode:dynamic}" (meant as text for the agent) raised NameError in the
last-12-hours branch, so harness_check crashed every tick from 11:55 to 15:07 and no targets were refreshed.
The usual tests never reached that branch. This flags any f-string field of the form {name:spec} whose name is
never bound in the file, which is how literal JSON-ish hints look when the braces are not doubled."""
import ast
import builtins
from pathlib import Path

OPS = Path(__file__).resolve().parent


def unbound_fields(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bound = set(dir(builtins))
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            bound.add(n.id)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(n.name)
        elif isinstance(n, ast.arg):
            bound.add(n.arg)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            bound.update((a.asname or a.name).split(".")[0] for a in n.names)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            bound.add(n.name)
    bad = []
    for n in ast.walk(tree):
        if isinstance(n, ast.FormattedValue) and n.format_spec is not None and isinstance(n.value, ast.Name) \
                and n.value.id not in bound:
            bad.append((path.name, n.lineno, n.value.id))
    return bad


if __name__ == "__main__":
    bad = [b for p in sorted(OPS.glob("*.py")) for b in unbound_fields(p)]
    assert not bad, f"f-string fields with unbound names (double the braces for literal text): {bad}"
    # the original bug must be caught
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "x.py"
        f.write_text('x = f"stock_and_price {mode:dynamic} 실행"\n', encoding="utf-8")
        assert unbound_fields(f), "detector missed {mode:dynamic}"
    print("OK")
