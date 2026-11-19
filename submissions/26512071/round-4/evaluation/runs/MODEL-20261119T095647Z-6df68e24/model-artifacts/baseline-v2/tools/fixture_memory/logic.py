import json
import os
STORAGE = 'fixture-memory.json'

STATUS_ORDER = {'QUOTED':1, 'AGREED':2, 'PAYMENT_PENDING':3, 'REFUSED':4, 'PENDING':5, 'UNKNOWN':6, 'SETTLED':7}


def run(args, kit):
    op = args.get('op')
    if op == 'ingest':
        event = args.get('event')
        if not isinstance(event, dict):
            raise ValueError('event must be a dict')
        if not os.path.exists(STORAGE):
            state = {'events': []}
        else:
            with open(STORAGE, 'r', encoding='utf-8') as f:
                try:
                    state = json.load(f)
                except Exception as e:
                    raise ValueError('Corrupt JSON in storage') from e
        # Check if source_ref exists
        existing = [e for e in state['events'] if e.get('source_ref') == event.get('source_ref')]
        if existing:
            # If identical, no-op
            if existing[0] == event:
                return {}
            # Else conflict
            raise ValueError('Conflicting event source_ref')
        state['events'].append(event)
        with open(STORAGE, 'w', encoding='utf-8') as f:
            json.dump(state, f)
        return {}
    elif op == 'view':
        binding = args.get('binding', {})
        at = args.get('at', 0)

        if not os.path.exists(STORAGE):
            # No data means UNKNOWN with reconcile
            return {'status': 'UNKNOWN', 'paid_count': 0, 'decision': 'RECONCILE'}

        with open(STORAGE, 'r', encoding='utf-8') as f:
            try:
                state = json.load(f)
            except Exception as e:
                raise ValueError('Corrupt JSON in storage') from e

        events = state.get('events', [])

        # Filter events with event_time <= at and observed_time <= at
        filtered = [e for e in events if e.get('event_time', 0) <= at and e.get('observed_time', 0) <= at]

        # Filter matching binding exactly including conditions
        def matches_binding(event, binding):
            for key in ['shop', 'order', 'sku', 'unit', 'checkout_hash']:
                if binding.get(key) != event.get(key):
                    return False
            b_cond = binding.get('conditions', {})
            e_cond = event.get('conditions', {})
            if b_cond != e_cond:
                return False
            return True

        matches = [e for e in filtered if matches_binding(e, binding)]

        if not matches:
            return {'status': 'UNKNOWN', 'paid_count': 0, 'decision': 'RECONCILE'}

        # Latest event by event_time
        latest = max(matches, key=lambda e: e.get('event_time', 0))
        status = latest.get('status')

        # Count distinct (shop, order, checkout_hash) for SETTLED
        settled_events = [e for e in filtered if e.get('status') == 'SETTLED']
        unique_settled = set((e.get('shop'), e.get('order'), e.get('checkout_hash')) for e in settled_events)
        paid_count = len(unique_settled)

        # Determine decision
        if status == 'SETTLED':
            decision = 'NO_RESEND'
        elif status in ['UNKNOWN', 'PAYMENT_PENDING']:
            decision = 'RECONCILE'
        else:
            decision = 'WAIT'

        return {'status': status, 'paid_count': paid_count, 'decision': decision}
    else:
        raise ValueError('Invalid op')
