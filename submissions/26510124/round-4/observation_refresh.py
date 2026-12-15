"""Refresh a verified model-forged reader without waiting for an LLM turn.

This coordinator cannot forge tools, quote, sign or pay. The existing role
toolbox still supplies permissions and execution guards. Market clock samples,
not a fixed host-clock correction, determine the refresh cadence.
"""
import hashlib
import json
import math
from pathlib import Path
import time

from evidence_guard import OUTPUTS
from purchase_repair import save
from strategy.observations import supply_timing
from strategy.runtime import read_evidence


def observation_age(data, now):
    if not isinstance(data, dict): return float('inf')
    stamps = []
    units = data.get('units')
    if not isinstance(units, list): return float('inf')
    for unit in units:
        if not isinstance(unit, dict): return float('inf')
        if unit.get('available') is True: stamps.append(unit.get('grade_observed_at'))
    if not units:
        proof=data.get('purchase_reconciliation') or data.get('bootstrap') or {}
        if (proof.get('checked_at')==data.get('observed_at')
                and data.get('money',{}).get('pending_outgoing_wei')==0
                and data.get('errors')==[] and data.get('service',{}).get('unresolved')==[]
                and type(data.get('observed_at')) in (int,float)
                and 0<=now-data['observed_at']<=300):
            stamps=[data.get('inventory_observed_at')]
    if not stamps: stamps = [data.get('observed_at')]
    if any(type(t) not in (int, float) or not math.isfinite(t) or t > now for t in stamps):
        return float('inf')
    return max(now-t for t in stamps)


def cadence(data, now):
    # An observation the harness could not reconcile blocks every sale and purchase, so replace it at once.
    # 2026-12-01: a checkout reserved the last free unit; with nothing "saleable" the next read was five
    # minutes away and the shop sat unreconciled until then. Repeated failures still back off in failed().
    if (isinstance(data,dict) and isinstance(data.get('units'),list) and data['units']
            and not (data.get('purchase_reconciliation') or data.get('bootstrap'))):
        return 15, 'unreconciled'
    # Stock is sold all day, independently of the wholesale opening hours.
    # A slow accounting pass must finish with a real, recent inventory GET.
    if (isinstance(data,dict) and isinstance(data.get('units'),list)
            and any(isinstance(u,dict) and u.get('available') is True for u in data['units'])):
        return 15, 'saleable_stock'
    try: timing = supply_timing(data, now)
    except (KeyError, ValueError, TypeError): timing = {}
    if timing.get('status') != 'estimated': return 60, 'schedule_refresh'
    if timing['opens_at_local']-60 <= now < timing['closes_at_local']:
        return 25, 'supply_window'
    return 300, 'background'


def verified_reader(shared, tool):
    """Require intact forge provenance and independent read-only admission."""
    if not tool: return False
    try:
        folder = Path(tool['dir'])
        if folder.is_symlink() or not folder.resolve().is_relative_to((Path(shared.root)/'tools').resolve()):
            return False
        permission = tool['perm']
        if (permission.get('wallet') or permission.get('exec') or permission.get('handles')
                or permission.get('identity') != ['shop']
                or not set(permission.get('write', [])) <= OUTPUTS): return False
        record = json.loads((folder/'forge.json').read_text())
        for name in ('logic.py', 'test.py', 'permission.yml'):
            file = folder/name
            if file.is_symlink() or hashlib.sha256(file.read_bytes()).hexdigest() != record['sha256'].get(name):
                return False
        from local_support import load_kit
        parsed = load_kit().forge_runner.parse_permission((folder/'permission.yml').read_text())
        if parsed.get('permission', {}) != permission: return False
        report = shared.evidence_guard.installed(tool)
        return bool(report and report.get('passed') is True)
    except (OSError, KeyError, ValueError, TypeError): return False


class ObservationRefresh:
    def __init__(self, owner, clock=time.time, monotonic=time.monotonic):
        self.owner, self.root = owner, Path(owner.root)
        self.clock, self.monotonic = clock, monotonic
        self.next_attempt = 0
        self.failures = 0
        self.last_success = None
        self.last_attempt = None
        self.last_state = None
        self.conflict = False

    def record(self, status, reason, **extra):
        row = dict(at=self.clock(), status=status, reason=reason,
                   last_attempt=self.last_attempt, last_success=self.last_success, **extra)
        save(self.root/'.local/observation-refresh.json', row)
        # Repeated busy/missing-tool polls do not flood logs. Attempts always log.
        state = (status, reason)
        if state != self.last_state or status in ('refreshed', 'failed'):
            path = self.root/'logs/observation-refresh.jsonl'
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('a') as stream: stream.write(json.dumps(row)+'\n')
        self.last_state = state
        return row

    def pending_customer(self):
        shop = self.owner.minds.get('shop')
        return bool(shop and any(not event.done.is_set() for event in list(shop.pending.values())))

    def admitted(self, tool):
        return verified_reader(self.owner.toolbox, tool)

    def tick(self):
        mono, now = self.monotonic(), self.clock()
        if mono < self.next_attempt: return None
        shared = self.owner.toolbox
        if not shared.execution_lock.acquire(blocking=False):
            return self.record('deferred', 'tool_busy')
        try:
            # Recheck under the same lock used for model calls/forges.
            data = read_evidence(self.root, 'shop', now)
            # Do not starve a stale-stock customer of the very observation they
            # need. Fresh customer work still wins over background polling.
            if self.pending_customer() and observation_age(data,now) <= 40:
                return self.record('deferred', 'customer_pending')
            interval, reason = cadence(data, now)
            if observation_age(data, now) < interval:
                return self.record('waiting', reason, refresh_after_seconds=interval-observation_age(data, now))
            self.next_attempt = mono+60  # Missing/invalid tools also retry at a bounded rate.
            if not self.admitted(shared.tools.get('shop_evidence')):
                return self.record('blocked', 'reader_not_verified')
            self.last_attempt = now
            self.record('running', reason)
            # Network reads run in an isolated snapshot, not under the sales/payment lock.
            shared.execution_lock.release()
            try:
                from background_observation import refresh
                result = refresh(shared)
            finally:
                shared.execution_lock.acquire()
            after = read_evidence(self.root, 'shop', self.clock())
            previous = data.get('observed_at', -1) if data else -1
            fresh = (isinstance(result, dict) and result.get('ok') is True
                     and after and after.get('observed_at', -1) > previous
                     and observation_age(after, self.clock()) <= 60
                     and after.get('errors') == [])
            if not fresh:
                # Say which of the four conditions failed: until 2026-12-02 the log held only the label.
                detail = (str(result.get('error'))[:200] if isinstance(result, dict) and result.get('ok') is not True
                          else 'no_result' if not isinstance(result, dict)
                          else 'not_newer' if not after or after.get('observed_at', -1) <= previous
                          else 'observation_errors: '+'; '.join(str(e)[:160] for e in (after.get('errors') or [])[:4])
                          if after.get('errors') != [] else 'older_than_60s')
                extra = {'detail': detail}
                try:   # Which accounting check stopped, when the reader itself was fine.
                    from strategy.purchased import last_stop
                    if after and after.get('errors') and last_stop.get(str(self.root.resolve())):
                        extra['reconciliation_stop'] = last_stop[str(self.root.resolve())]
                except Exception: pass
                return self.failed('reader_did_not_confirm_fresh_observations', **extra)
            self.failures = 0; self.conflict = False
            self.last_success = self.clock()
            self.next_attempt = self.monotonic()+5
            row = self.record('refreshed', reason, observed_at=after['observed_at'])
            # Use the just-completed accounting/stock scan before a periodic
            # watcher misses its freshness window. We still hold execution_lock.
            try:
                # New stock starts a pricing round between the two analysts at once.
                from market_agent import note_stock
                if 'market' in getattr(self.owner, 'minds', {}) and note_stock(self.root, [u['id'] for u in after.get('units', [])], self.clock()):
                    self.owner.wake_role('market')
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                pass   # Pricing rounds still run on the clock.
            watcher = getattr(self.owner, 'reservation_watch', None)
            if watcher is not None:
                state, changed, _ = watcher.tick(after, self.clock())
                if changed and state['released']:
                    self.owner.wake_role('marketing')
            from strategy.sale_pricing import price_review
            from strategy.runtime import policy
            price_review(self.root, after, self.clock(), policy()['shop'])
            from strategy.price_ladder import step as ladder_step
            if ladder_step(self.root, after, self.clock(), policy()['shop']): self.owner.wake_role('marketing')   # the next notice carries the new price
            try: opened = supply_timing(after, self.clock()).get('open') is True
            except (KeyError, ValueError, TypeError): opened = False
            if opened: self.owner.wake_role('inventory')
            return row
        except Exception as error:
            # No raw exceptions/tool output in operator logs (may contain tokens).
            return self.failed(type(error).__name__)
        finally:
            shared.execution_lock.release()

    def failed(self, reason, **details):
        # A snapshot that lost a race with our own purchase or checkout is not a broken reader. 2026-12-03: after
        # 15 of 20 purchases the read already under way came back as a conflict and the next one waited 30 s, so
        # the accounts were whole again a median 65 s after paying (29-43 s without the collision) and the
        # three-minute supply window closed before a second lot could be bought. Read again at once, one time.
        if details.get('detail') in ('observation_conflict_retry', 'observation_not_new') and not self.conflict:
            self.conflict = True
            self.next_attempt = self.monotonic()+3
            return self.record('failed', reason, retry_after_seconds=3, **details)
        self.conflict = False
        self.failures = min(self.failures+1, 3)
        delay = min(120, 30 * 2**(self.failures-1))
        self.next_attempt = self.monotonic()+delay
        return self.record('failed', reason, retry_after_seconds=delay, **details)

    def loop(self):
        while True:
            try: self.tick()
            except Exception:
                # Even a disk/logging error must not create a busy retry loop.
                self.next_attempt = self.monotonic()+60
            time.sleep(5)
