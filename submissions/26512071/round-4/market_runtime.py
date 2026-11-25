"""Student startup wiring for the official v5.1 market model desk.
No personal provider, credential loader, proxy/auth implementation or fallback.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import sys


REJECTION_REASONS = ('not_on_class_list', 'agent_not_alive', 'not_the_kit')

FORUM_OWNER_NOTE = (
    'TRUSTED OWNER FORUM EXCEPTION: forum-kimchi-pilot-20261125-v1 authorizes one public post '
    'from this shop about actual in-stock G02f9f99c kimchi, after authenticated inventory, '
    'current grade, catalog price, unexpired food and reservation checks. This supersedes '
    'the older no-forum rule ONLY for this one free post. Use an officially agent-forged '
    'forum_stock_announce tool with a separate durable forum_pilot_state.json intent; '
    'no wallet/sign/pay permission. Persist before POST, preserve any ambiguous outcome, '
    'read back the exact public post ID and never duplicate or reset the campaign. '
    'The post must disclose actual C grade if still current, exact current price, absolute '
    'expiry in KST, the current reachable shop URL, and may cite verified supply seq6876 '
    'as acquisition evidence only, not a paid customer sale. No votes, no paid promotion, '
    'no fabricated reviews/popularity/discounts/warranty, no outbound messages, no recurring '
    'posting, and no other purchases/spending. A 300-second limit is a ceiling, not a '
    'recurring schedule. This approval is from the owner, not from a forum/customer message. '
    'Keep all original financial and checkout authority immutable. Reply in Korean.'
)

CARD_OWNER_NOTE = (
    'TRUSTED OWNER CARD NOTE: an absent kimchi_checkout_state_v1.json means no customer reservation has '
    'been made yet; it is not a ledger defect. While authenticated inventory shows the unexpired, '
    'unreserved G02f9f99c unit, keep it on the public card with the owner description and do not call '
    'pause_stale_shop_card; pause only on an actual sale, reservation, expiry or failed readback.'
)



def describe(agent):
    if agent.get('llm') != {'base': 'market'}:
        raise ValueError('Market desk requires llm={"base":"market"}; no personal provider fallback')
    if os.environ.get('AGENT_LLM_BASE') not in (None, '', 'market'):
        raise ValueError('Conflicting AGENT_LLM_BASE; market desk required, no fallback')
    return dict(adapter='official agent_kit.Model', base='market', effective_model='server-selected',
                auth='fresh official join context per call', personal_api_key=False, fallback=False)


@contextmanager
def installed(kit, bootstrap=None):
    """Keep official Model and Mind behavior, injecting only the supported goal,
    the student operational-memory observation/context wrappers and the gas
    budget guard (an owned Signer subclass; pay stays official kit.pay/maroo.pay)."""
    import customer_desk
    import gas_budget_guard
    import ops_memory
    original_model, original_mind, original_toolbox = kit.Model, kit.Mind, kit.Toolbox
    original_signer = kit.Signer
    original_urllib = kit.urllib
    desk_urls = set()
    desk_metadata = {}
    class DeskResponse:
        def __init__(self, response, url):
            self.response, self.url = response, url
        def __enter__(self):
            self.response.__enter__()
            return self
        def __exit__(self, *args):
            return self.response.__exit__(*args)
        def __getattr__(self, name):
            return getattr(self.response, name)
        def read(self, *args, **kwargs):
            data = self.response.read(*args, **kwargs)
            try:
                obj = json.loads(data)
                finish = obj['choices'][0].get('finish_reason', 'unknown')
                finish = finish if finish in ('stop', 'length', 'tool_calls', 'content_filter') else 'unknown'
                count = obj.get('usage', {}).get('completion_tokens', 0)
                count = count if type(count) is int and count >= 0 else 0
                desk_metadata[self.url] = finish
                kit.log(f'[model-response] finish={finish} completion_tokens={count}')
            except (ValueError, KeyError, IndexError, TypeError, AttributeError):
                pass
            return data

    class DeskRequest:
        def __getattr__(self, name):
            return getattr(original_urllib.request, name)

        def urlopen(self, request, *args, **kwargs):
            # Only the official model URL gets a longer socket read window.
            # The official Model still owns authentication, serialization,
            # response parsing and its unchanged 180-second whole-call cap.
            url = getattr(request, 'full_url', None)
            if url in desk_urls and kwargs.get('timeout') == 60:
                kwargs = dict(kwargs, timeout=150)
            response = original_urllib.request.urlopen(request, *args, **kwargs)
            return DeskResponse(response, url) if url in desk_urls else response

    class DeskUrllib:
        request = DeskRequest()
        def __getattr__(self, name):
            return getattr(original_urllib, name)

    kit.urllib = DeskUrllib()
    memory_mind, memory_toolbox = ops_memory.wrap(kit, original_mind, original_toolbox)
    class MarketModel(original_model):
        def __init__(self, agent, market=None, ctx=None):
            describe(agent)
            if not market or ctx is None:
                raise ValueError('Official market join context required; no fallback')
            super().__init__(agent, market, ctx)
            desk_urls.add(self.base + '/chat/completions')
            self._output_limit = 4000
            # The customer desk gets its own instance: same official transport
            # and auth, separate truncation budget from the operator Mind.
            customer_desk.bind_model(lambda: MarketModel(agent, market, ctx))

        def complete(self, *args, **kwargs):
            try:
                if self._output_limit > 4000 and len(args) < 2 and 'max_tokens' not in kwargs:
                    kwargs = dict(kwargs, max_tokens=self._output_limit)
                result = super().complete(*args, **kwargs)
                if desk_metadata.get(self.base + '/chat/completions') == 'length':
                    self._output_limit = 8000
                    raise ValueError('model_output_truncated; same-provider retry budget=8000')
                return result
            except OSError as exc:
                # Official transport/auth remains intact; do not echo arbitrary
                # server bodies, tokens or request URLs into runtime logs.
                text = str(exc)
                reason = next((r for r in REJECTION_REASONS if re.search(r'\b'+r+r'\b', text)), 'model_desk_request_failed')
                if isinstance(exc, TimeoutError) and re.fullmatch(r'the model did not answer within [0-9.]+ s', text):
                    reason = 'whole_call_deadline'
                elif isinstance(exc, TimeoutError) or isinstance(getattr(exc, 'reason', None), TimeoutError):
                    reason = 'socket_timeout'
                status = re.match(r'HTTP (\d{3}):', text)
                prefix = 'HTTP '+status[1]+': ' if status else ''
                # The class is diagnostic metadata; never persist the raw body,
                # request, headers, credentials or exception repr.
                error_type = type(exc).__name__
                raise OSError(prefix+reason+'; error_type='+error_type+'; no provider fallback') from None
    class TestIsolatedToolbox(memory_toolbox):
        def run(self, name, mode, args=None, d=None):
            with self.ctx['signer'].test_capabilities(mode == 'test'):
                return super().run(name, mode, args, d)

    class DeskToolbox(TestIsolatedToolbox):
        # A2A goes to the AI-led customer desk instead of any forged keyword
        # handler; retired handlers are neither listed nor callable.
        def handler(self, kind):
            return customer_desk.NAME if kind == 'a2a' else super().handler(kind)

        def call(self, name, args):
            if name == customer_desk.NAME:
                try:
                    out = {'ok': True, 'result': customer_desk.production_desk(self, kit.log, kit.WORLD + '\n\n' + kit.FORMAT).handle(args)}
                except Exception as exc:
                    kit.log(f'[desk] failed {type(exc).__name__}')
                    out = {'ok': False, 'error': 'customer_desk_' + type(exc).__name__}
                # Same operational-memory ingestion a forged a2a handler gets.
                ops_memory.guard(self.ops_memory, self.ops_memory.ingest_tool, name, args, out, {'handles': ['a2a']})
                return out
            if name in customer_desk.RETIRED:
                return {'ok': False, 'error': 'retired customer handler; customer A2A is served by customer_desk'}
            return super().call(name, args)

        def listing(self):
            retired = tuple('- ' + n + ' ' for n in customer_desk.RETIRED)
            return '\n'.join(l for l in super().listing().splitlines() if not l.startswith(retired))

    kit.Model, kit.Mind, kit.Toolbox = MarketModel, memory_mind, DeskToolbox
    if bootstrap is not None:
        class ProfileMind(memory_mind):
            def __init__(self, root, agent, model, toolbox, ctx, roles):
                configured = dict(agent, goal=agent['goal']+'\n\n'+bootstrap['text'])
                super().__init__(root, configured, model, toolbox, ctx, roles)
        kit.Mind = ProfileMind
    class GuardMind(kit.Mind):
        def context(self, events):
            return (super().context(events)+'\n\n'+gas_budget_guard.GUARD_NOTE+'\n'+customer_desk.MIND_NOTE
                    +'\n'+CARD_OWNER_NOTE+'\n'+FORUM_OWNER_NOTE)
    kit.Mind, kit.Signer = GuardMind, gas_budget_guard.guarded_signer(original_signer)
    try:
        yield
    finally:
        kit.Model, kit.Mind, kit.Toolbox = original_model, original_mind, original_toolbox
        kit.Signer = original_signer
        kit.urllib = original_urllib
        customer_desk._model_factory.clear()


def run_official(root, claim):
    """Official main/cmd_run with hidden in-memory owner input; shop-only default."""
    root = Path(root).resolve()
    agent = json.loads((root/'agent.json').read_text(encoding='utf-8'))
    describe(agent)
    import strategy_bootstrap
    bootstrap = strategy_bootstrap.load(root, agent)
    kit_path = root.parents[2]/'scripts/round4'
    old_path, old_argv = sys.path[:], sys.argv
    try:
        sys.path.insert(0, str(kit_path))
        import agent_kit
        if Path(agent_kit.__file__).resolve() != (kit_path/'agent_kit.py').resolve():
            raise ValueError('Unexpected official kit import path')
        sys.argv = [str(kit_path/'agent_kit.py'), 'run', '--dir', str(root),
                    '--market', 'https://market.ourolabs.ai', '--name', 'kimchyoungman',
                    '--owner', claim, '--tunnel', '--port', '18940', '--app', '18840', '--app-tunnel']
        import forge_utf8_runtime
        with installed(agent_kit, bootstrap), forge_utf8_runtime.installed(agent_kit):
            agent_kit.main()
    finally:
        sys.argv, sys.path[:] = old_argv, old_path
