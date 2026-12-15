import fcntl
import json
from pathlib import Path
import time

STATE = Path('/tmp/qs_forum_gate.json')
GAP = 305


def send(post, payload, kit, *, customer=False):
    with STATE.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        now = time.time()
        state = json.loads(STATE.read_text()) if STATE.exists() else {}
        delay = state.get('next', 0) - now
        if not customer:
            delay = max(delay, state.get('customer_until', 0) - now)
        if delay > 0:
            if customer:
                state['customer_until'] = max(state.get('customer_until', 0), now + delay + 20)
                save(state)
            return {'status': 429, 'body': {'wait': delay, 'local': True}}
        result = post(payload, kit)
        if result['status'] == 200:
            state = {'next': time.time() + GAP}
        elif result['status'] == 429:
            wait = result.get('body', {}).get('wait')
            if isinstance(wait, (int, float)) and wait >= 0:
                state['next'] = time.time() + wait + 2
                if customer:
                    state['customer_until'] = state['next'] + 20
        save(state)
        return result


def save(state):
    tmp = STATE.with_suffix('.tmp')
    tmp.write_text(json.dumps(state))
    tmp.replace(STATE)
