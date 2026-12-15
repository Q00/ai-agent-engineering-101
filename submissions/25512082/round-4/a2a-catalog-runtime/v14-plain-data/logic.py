"""egg_catalog_reply v14 = v13 unchanged, only the three checkout reply texts (user approval 12/08 04:3x).

Why: the v12/v13 texts told the buyer to call buy({"agent":"quick_shelf"}) with "this original", which invites a
buyer to retype the checkout; the clearing house spec says the shop sends only the checkout_jwt as data and the
customer pays against it. The new texts point at data.checkout_jwt, ask to use it exactly as received (no copy,
retyping or edit), and name the signing shop wallet. Logic, checks, signing and the byte-identical vault delivery are
v13's, loaded by digest; nothing else changes.
"""
from hashlib import sha256
from pathlib import Path

_V13 = Path('a2a-catalog-runtime/v13-first-reply/logic.py')
if sha256(_V13.read_bytes()).hexdigest() != '03acf5620600f231a785900deb5ee454b5c57e23a169efbd59da36407609f16c':
    raise ValueError('v13 source digest mismatch')
_v13 = {'__name__': 'egg_catalog_reply_v13'}
exec(compile(_V13.read_bytes(), str(_V13), 'exec'), _v13)

WALLET = '0xc7C70F89236C7EF4aFfe6cf3cF9aAA60DDff2D76'
USE = (f'결제서는 이 응답의 data.checkout_jwt 값입니다(시장 규격 EIP191 JWT, quick_shelf 가게 지갑 {WALLET} 서명). '
       '받은 값을 복사·재입력·수정 없이 그대로 결제에 사용해 주세요.')
SAY_FIRST = ('{name} {grade}등급 1개, {price:,}크레딧(소비기한 {expiry} KST, 판매 카드 공개가) 구매 확정을 확인했습니다. ' + USE +
             ' 결제서는 한 번만 발급되며, 같은 대화에서 다시 요청하시면 같은 원본을 보내 드립니다.')
SAY_NEW = ('{price:,}크레딧 구매 확정을 확인했습니다. ' + USE +
           ' 결제서는 한 번만 발급되며, 같은 대화에서 다시 요청하시면 같은 원본을 보내 드립니다.')
SAY_RESEND = '구매 확정하신 결제서를 다시 보내 드립니다. 새로 발급한 것이 아니라 처음 발급된 같은 결제서입니다. ' + USE

_v13['SAY_FIRST'] = SAY_FIRST
_v13['_v12']['SAY_NEW'] = SAY_NEW
_v13['_v12']['SAY_RESEND'] = SAY_RESEND

first_reply = _v13['first_reply']
respond = _v13['respond']
run = _v13['run']
