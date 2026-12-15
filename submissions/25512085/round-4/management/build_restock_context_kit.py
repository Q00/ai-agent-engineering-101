"""Add only policy observations and instructions to the pre-auto Shop kit."""
import argparse
import ast
from pathlib import Path


def build(source):
    baseline = source

    def edit(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f"unexpected kit source around {old[:100]!r}")
        source = source.replace(old, new, 1)

    edit("class Toolbox:\n", "import shop_restock_context\n\n\nclass Toolbox:\n")
    edit('                raw = self.model.complete(model_input)\n',
         '''                if "shop" in self.roles:
                    current = shop_restock_context.status_prefix(self.root)
                    prefix = current + "\\\\n" + shop_restock_context.POLICY_RULES + "\\\\n\\\\n"
                    model_input = [dict(model_input[0], content=prefix + model_input[0]["content"]),
                                   *model_input[1:]]
                raw = self.model.complete(model_input)
''')
    edit('            out = _model_safe(out)\n            text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False, default=str)\n',
         '''            out = _model_safe(out)
            out, policy_prefix = shop_restock_context.observation(name, out, self.root) if "shop" in self.roles else (out, "")
            text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False, default=str)
''')
    edit('                           "observation": text[:2000]})',
         '''                           **({"observation_policy": policy_prefix} if policy_prefix else {}),
                           "observation": text[:2000]})''')
    edit('            messages.append({"role": "user", "content": "Observation: " + text[:OBS_LIMIT]})',
         '''            if policy_prefix:
                text = policy_prefix + "\\\\n" + text
            messages.append({"role": "user", "content": "Observation: " + text[:OBS_LIMIT]})''')
    verify(baseline, source)
    compile(source, "agent_kit.py", "exec")
    return source


def verify(before, after):
    """Apart from the import, only the model-turn body may differ."""
    def without_turn(text):
        tree = ast.parse(text)
        tree.body = [n for n in tree.body if not (isinstance(n, ast.Import)
                     and [a.name for a in n.names] == ["shop_restock_context"])]
        mind = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Mind")
        mind.body = [n for n in mind.body if getattr(n, "name", None) != "run_once"]
        return ast.dump(tree)

    if (without_turn(before) != without_turn(after)
            or any(token in after for token in ("AutoRestock", "auto_restock", "supply_lock", "restock_bundle"))):
        raise ValueError("unexpected executable Shop change")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(build(args.source.read_text(encoding="utf-8")), encoding="utf-8")
