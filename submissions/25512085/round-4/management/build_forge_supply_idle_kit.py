"""Stage a minimal Shop kit patch; never writes the live kit."""
import argparse
from pathlib import Path


def build(source):
    def edit(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f"unexpected kit source near {old[:90]!r}")
        source = source.replace(old, new, 1)

    edit("import shop_restock_context\n", "import shop_restock_context\n"
         "from approved_forge_supply_idle import SupplyActivity, track_supply_calls\n")
    edit("    def run(self, name, mode, args=None, *, deadline=None, handler_kind=None, required_bundle=None,\n",
         "    @track_supply_calls\n"
         "    def run(self, name, mode, args=None, *, deadline=None, handler_kind=None, required_bundle=None,\n")
    edit("    toolbox = Toolbox(d, ctx)\n    mind = Mind(d, agent, model, toolbox, ctx, roles)\n",
         """    toolbox = Toolbox(d, ctx)
    if "shop" in roles:
        toolbox.forge_supply_activity = SupplyActivity(d)
    mind = Mind(d, agent, model, toolbox, ctx, roles)
""")
    edit("daemon=True, name='forge-reservations').start()\n",
         """daemon=True, name='forge-reservations').start()
            threading.Thread(target=toolbox.forge_supply_activity.loop, args=(toolbox.stop_rescan, log),
                             daemon=True, name="forge-supply-activity").start()
""")
    compile(source, "agent_kit.py", "exec")
    return source


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(build(args.source.read_text(encoding="utf-8")), encoding="utf-8")
