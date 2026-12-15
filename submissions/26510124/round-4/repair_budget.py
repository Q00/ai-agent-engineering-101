"""Durable limits on generated repairs. A passing fixture is not live progress."""
import json
from pathlib import Path
import time


class RepairBudget:
    WINDOW = 3600
    PER_TOOL = 3
    TOTAL = 12

    def __init__(self, root):
        self.path = Path(root) / '.local/repair-budget.json'

    def read(self, now):
        try:
            state = json.loads(self.path.read_text())
            if not isinstance(state['attempts'], list) or not isinstance(state['awaiting_observation'], list):
                raise ValueError('invalid repair budget')
            state['attempts'] = [a for a in state['attempts'] if now - self.WINDOW < a['at'] <= now]
            return state
        except FileNotFoundError:
            return {'attempts': [], 'awaiting_observation': [], 'retry_after': 0}
        except (OSError, ValueError, KeyError, TypeError):
            # Corruption must not silently reset a spent budget.
            return {'attempts': [], 'awaiting_observation': [], 'retry_after': now + self.WINDOW,
                    'error': 'repair budget unreadable; preserve and inspect it'}

    def save(self, state):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix('.tmp')
        temp.write_text(json.dumps(state))
        temp.replace(self.path)

    def status(self, now=None):
        now = time.time() if now is None else now
        state = self.read(now)
        counts = {}
        for attempt in state['attempts']:
            name = attempt['tool']
            counts[name] = counts.get(name, 0) + 1
        return {'retry_after': state['retry_after'], 'backoff': state['retry_after'] > now,
                'awaiting_observation': state['awaiting_observation'],
                'attempts_last_hour': len(state['attempts']),
                'attempts_by_tool': counts,
                'remaining_by_tool': {name: max(0, self.PER_TOOL - count) for name, count in counts.items()},
                'remaining_total': max(0, self.TOTAL - len(state['attempts'])),
                'per_tool_limit': self.PER_TOOL, 'total_limit': self.TOTAL}

    def available(self, name, now=None):
        """Read-only eligibility; the forge entry point still consumes the attempt."""
        state = self.status(now)
        return (not state['backoff'] and state['remaining_total'] > 0
                and state['attempts_by_tool'].get(name, 0) < self.PER_TOOL
                and name not in state['awaiting_observation'])

    def admit(self, name, now=None):
        now = time.time() if now is None else now
        state = self.read(now)
        attempts = state['attempts']
        same = [a for a in attempts if a['tool'] == name]
        error = None
        if state['retry_after'] > now:
            error = 'Repair cooldown active; serve waiting customers, then sleep'
        elif len(same) >= self.PER_TOOL or len(attempts) >= self.TOTAL:
            state['retry_after'] = (same if len(same) >= self.PER_TOOL else attempts)[0]['at'] + self.WINDOW
            error = 'Repair limit reached: no more model-driven rewrites until retry_after'
        elif name in state['awaiting_observation']:
            # Force one real observation after a tested read-only revision.
            error = 'Call the installed reader once and inspect its observation before another forge'
            state['attempts'].append({'tool': name, 'at': now})
        if not error:
            state['attempts'].append({'tool': name, 'at': now})
        self.save(state)
        return {'error': error, 'retry_after': state['retry_after']} if error else None

    def installed_reader(self, name):
        state = self.read(time.time())
        if name not in state['awaiting_observation']:
            state['awaiting_observation'].append(name)
        self.save(state)

    def observed(self, name):
        state = self.read(time.time())
        if name in state['awaiting_observation']:
            state['awaiting_observation'].remove(name)
            self.save(state)
        # Never reset attempt counts on test success, a new source hash, changed
        # timestamps, or even an apparently successful live call.

    def reclassify_financial(self, name):
        """After verified restoration, remove a mistaken reader wait, not attempts."""
        if name not in ('shop_checkout', 'shop_purchase', 'shop_refund'):
            raise ValueError('Only canonical financial tools can be reclassified')
        state = self.read(time.time())
        if name in state['awaiting_observation']:
            state['awaiting_observation'].remove(name)
            self.save(state)
