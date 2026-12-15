"""ROLLING_SALE round 35 (owner chat 2026-12-06 "문제 있으면 해결하고 판매 잘 되게 세팅되어있는지 확인 후 아니면 수정").
24 h CONVERSE_LOG: 10 / 49 customer turns failed with 'not_reply_move' (the model answered with a move whose action is not
'reply'), so the customer got only the fallback text. sale_service.converse now asks the model ONE more time when the
first answer is not a valid reply move (not_json / not_reply_move / bad_intent), and records codes only:
'attempts' and 'first_action' (the action NAME the model used, never text). Facts, brief, intents and the buy path are
unchanged. Preimage == live sale_service 42599b34c02c6f96."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
n = 'sale_service.py'
(HERE / 'preserved_r34').mkdir(exist_ok=True)
assert hashlib.sha256((SALE / n).read_bytes()).hexdigest().startswith('42599b34c02c6f96'), n
shutil.copyfile(SALE / n, HERE / 'preserved_r34' / n)
shutil.copyfile(SALE / n, HERE / 'staged' / n)

OLD = """        try:
            import agent_kit as _kit
            system = _kit.WORLD + '\\n\\n' + _kit.FORMAT
            raw = model.complete([{'role': 'system', 'content': system},
                                  {'role': 'user', 'content': brief + '\\nFACTS_JSON:' + json.dumps(facts, ensure_ascii=False)}],
                                 max_tokens=700, timeout=60)
            t = (raw if isinstance(raw, str) else json.dumps(raw)).strip()
            if t.startswith('```'):
                t = t.strip('`'); t = t[t.index('{'):] if '{' in t else t
            try:
                mv = json.loads(t)
            except ValueError:
                mv = None
                rec['fail'] = 'not_json'
            args = mv.get('args') if isinstance(mv, dict) else None
            text = str((args or {}).get('text') or '').strip()[:900]
            data = (args or {}).get('data') if isinstance((args or {}).get('data'), dict) else {}
            intent = data.get('intent')
            want = data.get('sku') if data.get('sku') in [v['sku'] for v in offs] else (offs[0]['sku'] if len(offs) == 1 else None)
            ok = (isinstance(mv, dict) and mv.get('action') == 'reply' and intent in ('BUY_THIS_UNIT', 'OTHER')
                  and (intent != 'BUY_THIS_UNIT' or want is not None))
            if not ok and 'fail' not in rec:        # r19: which check failed (codes only)
                rec['fail'] = ('not_reply_move' if not (isinstance(mv, dict) and mv.get('action') == 'reply') else
                               'bad_intent' if intent not in ('BUY_THIS_UNIT', 'OTHER') else 'buy_without_sku')
"""
NEW = """        try:
            import agent_kit as _kit
            system = _kit.WORLD + '\\n\\n' + _kit.FORMAT
            for attempt in (1, 2):                  # r35: one retry when the first answer is not a valid reply move
                rec.pop('fail', None)
                raw = model.complete([{'role': 'system', 'content': system},
                                      {'role': 'user', 'content': brief + '\\nFACTS_JSON:' + json.dumps(facts, ensure_ascii=False)
                                       + ('' if attempt == 1 else
                                          '\\nYour previous answer was not a valid move. Answer with exactly ONE JSON move '
                                          'whose "action" is "reply" and whose args are {"text", "data"} as specified.')}],
                                     max_tokens=700, timeout=60)
                t = (raw if isinstance(raw, str) else json.dumps(raw)).strip()
                if t.startswith('```'):
                    t = t.strip('`'); t = t[t.index('{'):] if '{' in t else t
                try:
                    mv = json.loads(t)
                except ValueError:
                    mv = None
                    rec['fail'] = 'not_json'
                args = mv.get('args') if isinstance(mv, dict) else None
                text = str((args or {}).get('text') or '').strip()[:900]
                data = (args or {}).get('data') if isinstance((args or {}).get('data'), dict) else {}
                intent = data.get('intent')
                want = data.get('sku') if data.get('sku') in [v['sku'] for v in offs] else (offs[0]['sku'] if len(offs) == 1 else None)
                ok = (isinstance(mv, dict) and mv.get('action') == 'reply' and intent in ('BUY_THIS_UNIT', 'OTHER')
                      and (intent != 'BUY_THIS_UNIT' or want is not None))
                if not ok and 'fail' not in rec:        # r19: which check failed (codes only)
                    rec['fail'] = ('not_reply_move' if not (isinstance(mv, dict) and mv.get('action') == 'reply') else
                                   'bad_intent' if intent not in ('BUY_THIS_UNIT', 'OTHER') else 'buy_without_sku')
                rec['attempts'] = attempt
                if attempt == 1 and not ok:
                    act = mv.get('action') if isinstance(mv, dict) else None
                    rec['first_action'] = act if isinstance(act, str) and len(act) <= 40 else None
                    rec['first_fail'] = rec.get('fail')
                if ok or rec.get('fail') == 'buy_without_sku':
                    break
"""

patch(HERE / 'staged' / n, [(OLD, NEW)])
print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
