"""ROLLING_SALE round 19 (owner chat 2026-12-03: implement now, adopt later when few customers are around).
CONVERSE_LOG 12-03: 20/83 sales turns failed (ok False): 3 OSError, 17 with NO exception -> the model answered but the
move failed validation, and the log does not say which check. The customer then only gets the generic price-list fallback.
Fix (staged sale_service only):
 1. Each failed turn logs 'fail' = one reason code: not_json / not_reply_move / bad_intent / buy_without_sku /
    exception:<Class>. No model text, prompt or customer text is logged (only codes and lengths, as before).
 2. buy_without_sku (model says BUY_THIS_UNIT but names no listed sku while several offers are listed): instead of the
    generic fallback, ask once which product, listing the offer names with grade/price. Still never a checkout
    (BUY stays strict: a signed checkout claims the unit). The customer's next message is a fresh turn.
Preimage = live sale_service 712591dc3a0dc5e1 (r15)."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201' / 'sale_service.py'
ST = HERE / 'staged' / 'sale_service.py'
assert hashlib.sha256(LIVE.read_bytes()).hexdigest().startswith('712591dc3a0dc5e1')
(HERE / 'preserved_r18').mkdir(exist_ok=True)
shutil.copyfile(LIVE, HERE / 'preserved_r18' / 'sale_service.py')
shutil.copyfile(LIVE, ST)

patch(ST, [
("""            mv = json.loads(t)
            args = mv.get('args') if isinstance(mv, dict) else None""",
 """            try:
                mv = json.loads(t)
            except ValueError:
                mv = None
                rec['fail'] = 'not_json'
            args = mv.get('args') if isinstance(mv, dict) else None"""),
("""            ok = (isinstance(mv, dict) and mv.get('action') == 'reply' and intent in ('BUY_THIS_UNIT', 'OTHER')
                  and (intent != 'BUY_THIS_UNIT' or want is not None))
        except Exception as e:
            ok, text, intent = False, '', None
            rec['error_class'] = type(e).__name__""",
 """            ok = (isinstance(mv, dict) and mv.get('action') == 'reply' and intent in ('BUY_THIS_UNIT', 'OTHER')
                  and (intent != 'BUY_THIS_UNIT' or want is not None))
            if not ok and 'fail' not in rec:        # r19: which check failed (codes only)
                rec['fail'] = ('not_reply_move' if not (isinstance(mv, dict) and mv.get('action') == 'reply') else
                               'bad_intent' if intent not in ('BUY_THIS_UNIT', 'OTHER') else 'buy_without_sku')
        except Exception as e:
            ok, text, intent = False, '', None
            rec['error_class'] = type(e).__name__
            rec['fail'] = 'exception:' + type(e).__name__"""),
("""        if not ok:
            return {'buy': False, 'answer': fallback}
        if intent == 'BUY_THIS_UNIT':""",
 """        if not ok and rec.get('fail') == 'buy_without_sku':   # r19: ask once which listed product
            ask = ('어느 상품을 사실지 상품명을 한 번 더 말씀해 주세요: '
                   + ' / '.join('%s(등급 %s, %d크레딧)' % (offer_name(v), v['grade'], v['price']) for v in offs))
            return {'buy': False, 'answer': {'reply': ask, 'state': 'input_required'}}
        if not ok:
            return {'buy': False, 'answer': fallback}
        if intent == 'BUY_THIS_UNIT':"""),
])
print('staged sale_service', hashlib.sha256(ST.read_bytes()).hexdigest()[:16])
