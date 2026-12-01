"""Patch the verified v5.3 Shop source without touching payment or checkout code."""
import argparse
from pathlib import Path


def build(source):
    def edit(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f"unexpected kit source around {old[:100]!r}")
        source = source.replace(old, new, 1)

    edit("class Toolbox:\n", "import shop_auto_restock\n\n\nclass Toolbox:\n")
    edit("        self.activation, self.warnings = {}, {}\n",
         "        self.activation, self.warnings = {}, {}\n        self.supply_lock = threading.Lock()\n")
    edit('    def call(self, name, args, *, deadline=None, handler_kind=None):\n'
         '        out = self.run(name, "call", args, deadline=deadline, handler_kind=handler_kind)\n',
         '''    def restock_bundle(self):
        with self.lock:
            if self._refresh("supply_batch"):
                self._write_status()
            tool = self.tools.get("supply_batch")
            if tool and "supply_batch" not in self.warnings:
                return tool["snapshot"].bundle_sha
        return None

    def call(self, name, args, *, deadline=None, handler_kind=None, required_bundle=None, defer_if=None):
        supply = name in {"supply_batch", "supply_stock"}
        if supply and not self.supply_lock.acquire(blocking=False):
            return {"ok": False, "error": "another supply tool is running", "_deferred": True}
        try:
            out = self.run(name, "call", args, deadline=deadline, handler_kind=handler_kind,
                           required_bundle=required_bundle, defer_if=defer_if)
        finally:
            if supply:
                self.supply_lock.release()
        if out.get("_deferred"):
            return out
''')
    edit('        self.app_tools = {}', '        self.auto_restock = None\n        self.app_tools = {}')
    edit('                model_input = messages + [{"role": "user", "content": ref}] if ref else messages\n'
         '                raw = self.model.complete(model_input)\n',
         '''                model_input = messages + [{"role": "user", "content": ref}] if ref else messages
                notice = None
                if "shop" in self.roles:
                    notice = self.auto_restock.model_notice() if self.auto_restock else None
                    current = shop_auto_restock.status_prefix(self.root)
                    system_current = current + "\\\\n" + shop_auto_restock.POLICY_RULES
                    if notice:
                        system_current += "\\\\n" + notice + " " + current
                    model_input = [dict(model_input[0], content=system_current + "\\\\n\\\\n" + model_input[0]["content"]),
                                   *model_input[1:]]
                raw = self.model.complete(model_input)
                if notice:
                    self.auto_restock.ack_notice(notice)
''')
    edit('            out = _model_safe(out)\n            text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False, default=str)\n',
         '''            out = _model_safe(out)
            out, policy_prefix = shop_auto_restock.observation(name, out, self.root) if "shop" in self.roles else (out, "")
            text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False, default=str)
''')
    edit('                           "observation": text[:2000]})',
         '''                           **({"observation_policy": policy_prefix} if policy_prefix else {}),
                           "observation": text[:2000]})''')
    edit('            messages.append({"role": "user", "content": "Observation: " + text[:OBS_LIMIT]})',
         '''            if policy_prefix:
                text = policy_prefix + "\\\\n" + text
            messages.append({"role": "user", "content": "Observation: " + text[:OBS_LIMIT]})''')
    edit('        threading.Thread(target=mind.loop, daemon=True).start()\n',
         '''        if "shop" in roles and market.base.rstrip("/") == shop_auto_restock.MARKET:
            mind.auto_restock = shop_auto_restock.AutoRestock(toolbox, mind, market.c, log)
            threading.Thread(target=mind.auto_restock.loop, args=(toolbox.stop_rescan,), daemon=True,
                             name="shop-auto-restock").start()
        threading.Thread(target=mind.loop, daemon=True).start()
''')
    compile(source, "agent_kit.py", "exec")
    return source


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(build(args.source.read_text(encoding="utf-8")), encoding="utf-8")
