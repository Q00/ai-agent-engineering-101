"""Fixed owner RPC bodies for the forum tool (loaded by path from decision_transport_launch; empty request body only).
forge   : once-only durable intent -> exactly ONE svc.model.complete(WORLD+FORMAT, fixed GENERATION_BRIEF) -> the reply
          must be a forge_tool move for forum_kleenex_announce -> box.forge (HOLD-denied -> ForumPhase -> one-forge gate
          -> original SDK forge + sandbox test). No retry on any error. Posting is impossible in this registration.
announce: args derived server-side from the OPEN verified sale phase activation only -> box.call(forum tool) ->
          ForumPhase (Parent logic pin + open sale phase) -> original SDK call. Phase is unregistered after each op.
Never returns tokens, keys, raw replies or exception messages; raw reply is kept privately with its sha."""
import hashlib, json, os, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
BRIEF = HERE / 'GENERATION_BRIEF.md'
STATE = HERE / 'rpc_state'
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import forum_forge_gate as gate_mod   # noqa: E402


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _excl(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0), 0o444)
    try:
        os.write(fd, json.dumps(obj, sort_keys=True, ensure_ascii=False).encode('utf-8')); os.fsync(fd)
    finally:
        os.close(fd)


def _env(svc):
    """(hold module, gate config, state dir). Production: the installed D/hold_maintenance + LIVE gate + fixed state.
    Injection is accepted only for a box whose root is NOT the production Root."""
    box = getattr(svc, 'box', None)
    if box is None:
        raise RuntimeError('toolbox_unavailable')
    prod = Path(box.root).resolve() == ROOT.resolve()
    if prod:
        hold = sys.modules.get('hold_maintenance')
        if hold is None or Path(hold.__file__).resolve() != (D / 'hold_maintenance.py').resolve():
            raise RuntimeError('installed_hold_unavailable')
        return hold, gate_mod.LIVE, STATE
    fx = getattr(svc, 'forum_fixture', None)
    if not fx:
        raise RuntimeError('fixture_injection_required_off_root')
    return fx['hold'], fx['gate_config'], Path(fx['state'])


def _register(svc, hold, cfg, allow_call):
    import forum_phase
    gate = gate_mod.Gate(cfg)
    ph = forum_phase.ForumPhase(svc.box, hold, gate, allow_call=allow_call)
    p = hold.register_forum_phase(svc.box, ph)
    if p:
        raise RuntimeError('register_' + p[0])
    return gate


def _strict(text):
    def pairs(kv):
        d = {}
        for k, v in kv:
            if k in d:
                raise ValueError('duplicate key')
            d[k] = v
        return d
    t = text.strip()
    if t.startswith('```'):
        t = t.strip('`')
        t = t[t.index('{'):] if '{' in t else t
    return json.loads(t, object_pairs_hook=pairs)


def forge(svc):
    try:
        hold, cfg, st = _env(svc)
    except Exception as e:
        return 409, {'ok': False, 'error': 'forum_env_' + type(e).__name__}
    gate = gate_mod.Gate(cfg)
    if gate.slot_state() != 'OPEN':
        return 409, {'ok': False, 'error': 'forge_slot_used', 'gate': gate.status()}
    brief = BRIEF.read_bytes()
    try:
        _excl(st / 'generation_intent.json', {'at': time.time(), 'brief_sha256': _sha(brief), 'pid': os.getpid()})
    except FileExistsError:
        return 409, {'ok': False, 'error': 'generation_already_attempted'}
    record = {'brief_sha256': _sha(brief), 'started_at': time.time()}
    try:
        _register(svc, hold, cfg, allow_call=False)
    except Exception as e:
        record.update(outcome='rejected', reason='register_failed:' + type(e).__name__)
        _excl(st / 'generation_result.json', record)
        return 409, {'ok': False, 'error': record['reason']}
    try:
        system = svc.kit.WORLD + '\n\n' + svc.kit.FORMAT
        try:
            text = svc.model.complete([{'role': 'system', 'content': system},
                                       {'role': 'user', 'content': brief.decode('utf-8')}], max_tokens=6000, timeout=170)
        except Exception as e:
            record.update(outcome='model_error', error_class=type(e).__name__)
            _excl(st / 'generation_result.json', record)
            return 502, {'ok': False, 'error': 'model_error', 'error_class': type(e).__name__}
        raw = text if isinstance(text, str) else json.dumps(text)
        (st / 'raw_model_reply.txt').write_text(raw, encoding='utf-8')
        record['raw_reply_sha256'] = _sha(raw.encode('utf-8'))
        try:
            move = _strict(raw)
        except ValueError:
            record.update(outcome='rejected', reason='reply_not_strict_json')
            _excl(st / 'generation_result.json', record)
            return 422, {'ok': False, 'error': record['reason']}
        args = move.get('args') if isinstance(move, dict) else None
        if move.get('action') != 'forge_tool' or not isinstance(args, dict) or args.get('name') != gate_mod.ALLOWED:
            record.update(outcome='rejected', reason='reply_not_forge_of_allowed_tool')
            _excl(st / 'generation_result.json', record)
            return 422, {'ok': False, 'error': record['reason']}
        out = svc.box.forge(args)
        ok = isinstance(out, dict) and out.get('test') == 'passed'
        record.update(outcome='forged' if ok else 'forge_refused_or_failed',
                      forge_result=out if isinstance(out, str) else {k: out.get(k) for k in ('test', 'tool', 'version', 'error')},
                      gate=gate.status(), finished_at=time.time())
        _excl(st / 'generation_result.json', record)
        return (200 if ok else 422), {'ok': ok, 'outcome': record['outcome'], 'gate': record['gate']['slots']}
    finally:
        hold.unregister_forum_phase(svc.box)


def announce(svc):
    try:
        hold, cfg, st = _env(svc)
        rt = hold._phase_for(svc.box)
        if rt is None or not rt.is_open():
            return 409, {'ok': False, 'error': 'sale_window_closed'}
        a = rt.activation
        args = {k: a[k] for k in ('sku', 'unit', 'grade', 'price', 'shop_url', 'activation_id', 'not_after')}
        _register(svc, hold, cfg, allow_call=True)
    except Exception as e:
        return 409, {'ok': False, 'error': 'announce_precheck_' + type(e).__name__}
    try:
        out = svc.box.call(gate_mod.ALLOWED, args)
        res = out.get('result') if isinstance(out, dict) else None
        safe = {k: res.get(k) for k in ('status', 'reason', 'post_id', 'readback')} if isinstance(res, dict) else None
        rec = {'at': time.time(), 'activation_id': args['activation_id'], 'ok': bool(isinstance(out, dict) and out.get('ok')),
               'result': safe, 'error': (out or {}).get('error') if isinstance(out, dict) and not out.get('ok') else None}
        st.mkdir(parents=True, exist_ok=True)
        with open(st / 'announce_log.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
        return (200 if rec['ok'] else 422), {'ok': rec['ok'], 'result': safe, 'error': rec['error']}
    finally:
        hold.unregister_forum_phase(svc.box)
