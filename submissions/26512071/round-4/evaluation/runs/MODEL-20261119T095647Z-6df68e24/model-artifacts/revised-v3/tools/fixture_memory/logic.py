import json
import os

def run(args, kit):
    state = {}
    filepath = 'fixture-memory.json'
    # Load existing state if file exists
    if os.path.isfile(filepath):
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                state = json.load(f)
        except Exception:
            # Corrupted file treated as empty
            state = {}

    new_events = args.get('events')
    if not isinstance(new_events, list):
        raise ValueError('events must be a list')
    for i, ev in enumerate(new_events):
        if not isinstance(ev, dict):
            raise ValueError(f'event {i} not a dict')

    all_events = state.get('events', []) + new_events
    seen = set()
    filtered = []
    for ev in all_events:
        ev_id = ev.get('id')
        if ev_id and ev_id not in seen:
            filtered.append(ev)
            seen.add(ev_id)

    filtered.sort(key=lambda x: x.get('observed_time', 0))

    status_order = {'REFUSED':0,'UNKNOWN':0,'QUOTED':1,'AGREED':2,'PAYMENT_PENDING':3,'SETTLED':4}
    final_status = 'UNKNOWN'
    last_val = 0
    for ev in filtered:
        st = ev.get('status')
        val = status_order.get(st,0)
        if val >= last_val:
            final_status = st
            last_val = val

    paid_count = 0
    for ev in filtered:
        if ev.get('status') == 'SETTLED':
            # Only count if binding keys present
            if all(k in ev for k in ('shop','SKU','reason','checkout_hash')):
                paid_count += 1

    state = {
        'events': filtered,
        'final_status': final_status,
        'paid_count': paid_count
    }

    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(state, f, ensure_ascii=False)

    return state
