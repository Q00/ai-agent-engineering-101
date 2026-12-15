"""One-shot, exact-match patch of market_runtime.py installing the customer desk (kept as evidence)."""
from pathlib import Path
p = Path(__file__).resolve().parents[2] / 'market_runtime.py'
s = p.read_text(encoding='utf-8')
R = [
("    import gas_budget_guard\n    import ops_memory\n",
 "    import customer_desk\n    import gas_budget_guard\n    import ops_memory\n"),
("            desk_urls.add(self.base + '/chat/completions')\n            self._output_limit = 4000\n",
 "            desk_urls.add(self.base + '/chat/completions')\n            self._output_limit = 4000\n"
 "            # The customer desk gets its own instance: same official transport\n"
 "            # and auth, separate truncation budget from the operator Mind.\n"
 "            customer_desk.bind_model(lambda: MarketModel(agent, market, ctx))\n"),
("    kit.Model, kit.Mind, kit.Toolbox = MarketModel, memory_mind, TestIsolatedToolbox\n",
 r"""    class DeskToolbox(TestIsolatedToolbox):
        # A2A goes to the AI-led customer desk instead of any forged keyword
        # handler; retired handlers are neither listed nor callable.
        def handler(self, kind):
            return customer_desk.NAME if kind == 'a2a' else super().handler(kind)

        def call(self, name, args):
            if name == customer_desk.NAME:
                try:
                    return {'ok': True, 'result': customer_desk.production_desk(self, kit.log).handle(args)}
                except Exception as exc:
                    kit.log(f'[desk] failed {type(exc).__name__}')
                    return {'ok': False, 'error': 'customer_desk_' + type(exc).__name__}
            if name in customer_desk.RETIRED:
                return {'ok': False, 'error': 'retired customer handler; customer A2A is served by customer_desk'}
            return super().call(name, args)

        def listing(self):
            retired = tuple('- ' + n + ' ' for n in customer_desk.RETIRED)
            return '\n'.join(l for l in super().listing().splitlines() if not l.startswith(retired))

    kit.Model, kit.Mind, kit.Toolbox = MarketModel, memory_mind, DeskToolbox
"""),
(r"""+'\n\n'+gas_budget_guard.GUARD_NOTE
""", r"""+'\n\n'+gas_budget_guard.GUARD_NOTE+'\n'+customer_desk.MIND_NOTE
"""),
("        kit.Signer = original_signer\n        kit.urllib = original_urllib\n",
 "        kit.Signer = original_signer\n        kit.urllib = original_urllib\n        customer_desk._model_factory.clear()\n"),
]
for a, b in R:
    assert s.count(a) == 1, a
    s = s.replace(a, b)
p.write_text(s, encoding='utf-8')
print('patched')
