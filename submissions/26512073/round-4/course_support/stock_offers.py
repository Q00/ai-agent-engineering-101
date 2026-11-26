"""Track confirmed forum announcements; a card update is not a forum publication."""
import json
import math
from pathlib import Path
import time


class StockOffers:
    def __init__(self, root):
        self.path = Path(root) / '.kit/stock-offers.json'

    def read(self):
        if not self.path.exists():
            return {'version': 1, 'published': {}, 'uncertain': {}, 'retry_after': 0}
        state = json.loads(self.path.read_text(encoding='utf-8'))
        if state.get('version') != 1 or not isinstance(state.get('published'), dict) or not isinstance(state.get('uncertain'), dict):
            raise ValueError('Invalid stock-offer receipts; preserve and inspect, do not repost blindly')
        return state

    def save(self, state):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix('.tmp')
        temporary.write_text(json.dumps(state), encoding='utf-8')
        temporary.replace(self.path)

    def due(self, stock_hash):
        state = self.read()
        return bool(stock_hash and stock_hash not in state['published'] and stock_hash not in state['uncertain']
                    and time.time() >= state.get('retry_after', 0))

    def notification_key(self, stock_hash):
        return f"{stock_hash}:{self.read().get('retry_after', 0)}"

    def record(self, stock_hash, result):
        state = self.read()
        result = result if isinstance(result, dict) else {}
        data = result.get('result') if isinstance(result.get('result'), dict) else {}
        body = data.get('data') or {}
        post = body.get('post') if isinstance(body, dict) else None
        if result.get('ok') and data.get('status') == 200 and type(post) is int and post > 0:
            state['published'][stock_hash] = {'post': post, 'at': time.time()}
            state['uncertain'].pop(stock_hash, None)
            outcome = 'published'
        elif data.get('status') == 429:
            wait = body.get('wait', 300) if isinstance(body, dict) else 300
            wait = wait if type(wait) in (int, float) and math.isfinite(wait) and wait > 0 else 300
            state['retry_after'] = time.time() + wait
            outcome = 'cooldown'
        else:
            # A timeout may follow a successful server-side POST. Never blindly repeat it.
            state['uncertain'][stock_hash] = {'at': time.time(), 'status': data.get('status'),
                                            'error': result.get('error') or 'No confirmed forum post id'}
            outcome = 'unconfirmed'
        self.save(state)
        return outcome
