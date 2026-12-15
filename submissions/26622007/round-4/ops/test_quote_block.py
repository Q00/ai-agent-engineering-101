"""The shared quote block: one shown price per SKU and grade (operator 11/26 12:40, item 2).
python3 -I ops/test_quote_block.py"""
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = [os.path.join(HERE, 'tools_src', 'check_item_inventory', 'logic.py'),
         os.path.join(HERE, 'tools_src', 'write_shop_card', 'logic.py'),
         os.path.join(HERE, 'tools_src', 'refresh_full_card', 'logic.py'),
         os.path.join(HERE, 'tools_src', 'private_checkout', 'logic.py'),
         os.path.join(HERE, 'restock_shoutout', 'logic.py')]
START, END = '# --- shared quote block', '# --- end shared quote block'


def block(path):
    s = open(path, encoding='utf-8').read()
    return s[s.index(START):s.index(END)]


def main():
    texts = [block(p) for p in FILES]
    assert len(set(texts)) == 1, 'the quote block differs between tools'
    ns = {'json': json, 'os': os}
    exec(texts[0], ns)
    T = 1795660000.0
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'quotes.json')
        assert ns['quotes_load'](p) == {}
        floors = {'C': 4000, 'B': 6000}
        assert ns['quote_prices']({}, 'G1', floors, T) == {'C': None, 'B': None}
        assert ns['quote_set'](p, 'G1', {'C': 9000}, floors, 'test', T) == {'C': 9000}
        assert ns['quote_set'](p, 'G1', {'C': 5000}, floors, 'test', T + 1) == {'C': 9000}      # first one wins
        assert ns['quote_set'](p, 'G1', {'B': 8900}, floors, 'test', T + 2) == {'B': 9000}      # B never under C
        q = ns['quotes_load'](p)
        assert ns['quote_prices'](q, 'G1', floors, T + 3) == {'C': 9000, 'B': 9000}
        assert ns['quote_set'](p, 'G1', {'C': 5000}, floors, 'test', T + 4, replace=True) == {'C': 5000}
        q = ns['quotes_load'](p)
        assert ns['quote_prices'](q, 'G1', floors, T + 5) == {'C': 5000, 'B': 9000}
        assert ns['quote_set'](p, 'G1', {'C': 9900}, floors, 'test', T + 6, replace=True) == {'C': 9000}  # not over B
        up = {'C': 12541, 'B': 6000}                    # dearer C units since: the stored C 9,000 is shown at its floor
        assert ns['quote_set'](p, 'G1', {'C': 9500}, up, 'test', T + 7) == {'C': 12541}         # review r1 I5
        assert ns['quote_prices'](ns['quotes_load'](p), 'G1', up, T + 7) == {'C': 12541, 'B': 12541}
        assert ns['quote_set'](p, 'G1', {'C': 9900}, {'C': 9500, 'B': 6000}, 't', T + 7, replace=True) == {'C': 9500}
        q = ns['quotes_load'](p)
        assert ns['quote_prices'](q, 'G1', {'C': 9500, 'B': 6000}, T + 8) == {'C': 9500, 'B': 9500}   # shown in order
        assert ns['quote_prices'](q, 'G1', {'C': 9800, 'B': 6000}, T + 8) == {'C': 9800, 'B': 9800}   # floor rose
        assert ns['quote_prices'](q, 'G1', floors, T + 24 * 3600 + 10) == {'C': None, 'B': None}      # a day old: gone
        ns['quote_set'](p, 'G2', {'A': 7000}, {'A': 3000}, 't', T + 24 * 3600 + 11)
        assert set(ns['quotes_load'](p)) == {'G2|A'}                                                  # old rows pruned
        open(p, 'w').write('not json')
        assert ns['quotes_load'](p) == {}
        assert ns['quote_set'](p, 'G3', {'B': 100}, {'B': 500}, 't', T) == {'B': 500}                # never under floor
        # cash-out (11/27): only a fresh quote stored by 'cashout' carries a floor under the goal (3) floor
        cq = {'G4|C': {'price': 11790, 'ts': T, 'by': 'cashout', 'floor': 11790},
              'G4|B': {'price': 11790, 'ts': T, 'by': 'forum_menu', 'floor': 11790},
              'G5|C': {'price': 300, 'ts': T, 'by': 'cashout', 'floor': 300},
              'G6|C': {'price': 5000, 'ts': T, 'by': 'cashout', 'floor': '5000'}}
        assert ns['quote_floor'](cq, 'G4', 'C', T) == 11790 and ns['quote_floor'](cq, 'G4', 'B', T) is None
        assert ns['quote_prices'](cq, 'G4', {'C': 12778, 'B': 12778}, T) == {'C': 11790, 'B': 12778}
        assert ns['quote_floor'](cq, 'G5', 'C', T) is None                                            # under 420: no
        assert ns['quote_prices'](cq, 'G5', {'C': 900}, T) == {'C': 900}
        assert ns['quote_floor'](cq, 'G6', 'C', T) is None                                            # odd floor: no
        assert ns['quote_floor'](cq, 'G4', 'C', T + 24 * 3600 + 1) is None                            # a day old
        assert ns['quote_prices'](cq, 'G4', {'C': 10000}, T) == {'C': 11790}                          # floor lower: price
        ns['quote_set'](p, 'G7', {'C': 9000}, {'C': 9500}, 't', T)                                    # quote_set never
        assert ns['quote_floor'](ns['quotes_load'](p), 'G7', 'C', T) is None                          # writes cashout
        # markdown (재고 정리 11/30 18:5x): Gf94dc1cb only, shown 11,500 and floor 9,500 for every unit, any hours left
        assert ns['MARKDOWN'] == {'Gf94dc1cb': (11500, 9500)}
        D, cf = 'Gf94dc1cb', 31533                                                                    # cost floor
        old = {D + '|B': {'price': 47175, 'ts': T, 'by': 'check_item_inventory'},
               D + '|C': {'price': 37740, 'ts': T, 'by': 'check_item_inventory'}}
        assert ns['quote_get'](old, D, 'B', T) == 11500 and ns['quote_get']({}, D, 'C', T + 9e6) == 11500
        assert ns['quote_floor'](old, D, 'B', T) is None                                              # not a cash-out row
        assert ns['quote_prices'](old, D, {'C': cf, 'B': cf}, T) == {'C': 11500, 'B': 11500}          # never raised to cost
        assert ns['quote_prices']({}, D, {'B': cf}, T + 9e6) == {'B': 11500}                          # no TTL
        far = {'unit': 'u1', 'sku': D, 'grade': 'B', 'expires_at': T + 22 * 86400, 'cost': 30802}
        assert ns['unit_cash'](old, far, T) == 9500                                                   # 22 days left
        assert ns['unit_cash'](old, dict(far, expires_at=None), T) == 9500                            # undated too
        assert ns['unit_cash'](old, dict(far, grade='?'), T) is None                                  # A, B or C only
        assert ns['unit_cash'](old, dict(far, sku=['Gf94dc1cb']), T) is None                          # odd sku: no error
        assert ns['quote_get'](old, ['x'], 'B', T) is None
        cash = {D + '|C': {'price': 8000, 'ts': T, 'by': 'cashout', 'floor': 8000}}                   # a later cash-out row
        near, farc = dict(far, grade='C', expires_at=T + 10 * 3600), dict(far, grade='C')
        assert ns['unit_cash'](cash, near, T) == 8000 and ns['unit_cash'](cash, farc, T) == 9500      # the lower one
        assert ns['quote_floor'](cash, D, 'C', T + 24 * 3600 + 1) is None                             # stale row: gone
        assert ns['unit_cash'](cash, near, T + 24 * 3600 + 1) == 9500
        # margin-2040 (대표님 11/30 #14522): cash-out is for grade C only; a B cash-out row gives no floor
        assert ns['CASH_GRADES'] == ('C',)
        bcash = {D + '|B': {'price': 8000, 'ts': T, 'by': 'cashout', 'floor': 8000}, 'G9|B': {'price': 2000, 'ts': T, 'by': 'cashout', 'floor': 2000}}
        assert ns['quote_floor'](bcash, D, 'B', T) is None and ns['unit_cash'](bcash, dict(far, expires_at=T + 10 * 3600), T) == 9500
        assert ns['quote_floor'](bcash, 'G9', 'B', T) is None
        assert ns['unit_cash'](bcash, dict(far, sku='G9', expires_at=T + 10 * 3600), T) is None
        assert ns['quote_prices'](bcash, 'G9', {'B': 3420}, T) == {'B': 3420}                         # raised to the floor
        # every other SKU: unchanged
        other = {'G8|B': {'price': 47175, 'ts': T, 'by': 'check_item_inventory'}}
        assert ns['quote_prices'](other, 'G8', {'B': cf}, T) == {'B': 47175}
        assert ns['quote_prices'](other, 'G8', {'B': 50000}, T) == {'B': 50000}
        assert ns['unit_cash'](other, dict(far, sku='G8'), T) is None
        assert ns['quote_get'](other, 'G8', 'B', T + 24 * 3600 + 1) is None
        ns['quote_set'](p, D, {'B': 47175}, {'B': cf}, 't', T, replace=True)                          # a requote of D
        assert ns['quote_prices'](ns['quotes_load'](p), D, {'B': cf}, T) == {'B': 11500}              # still 11,500
        # cand3-1207-0910: goodscash liquidation floor for aged (>=24h) high-ticket goods (>=80k list)
        fg_old = {'unit': 'fg1', 'sku': 'G4e4eabdb', 'kind': 'goods', 'grade': 'A', 'cost': 413405,
                  'list_price': 649000, 'supplied_at': T - 30 * 3600, 'expires_at': None}
        fg_new = dict(fg_old, unit='fg2', supplied_at=T - 20 * 3600)
        fg_cheap = dict(fg_old, unit='fg3', list_price=30000, cost=14000)
        fg_food = dict(fg_old, unit='fg4', kind='food')
        assert ns['goods_liq_floor'](fg_old, T) == 430849
        assert ns['goods_liq_floor'](dict(fg_old, grade='B'), T) == 475420
        assert ns['goods_liq_floor'](fg_new, T) is None
        # 12/07 18:10 + rank1: GOODS_LIQ_LIST=0 covers all goods (>=24h), below=True opt-in steps down smoothly at 40h/48h/72h
        assert ns['goods_liq_floor'](fg_cheap, T) == 14803
        assert ns['goods_liq_floor'](fg_food, T) is None
        fg_42 = dict(fg_old, supplied_at=T - 42.7 * 3600)
        fg_50b = dict(fg_old, grade='B', supplied_at=T - 50 * 3600)
        fg_75b = dict(fg_old, grade='B', supplied_at=T - 75 * 3600)
        assert ns['goods_liq_floor'](fg_42, T, False) == 430849
        assert ns['goods_liq_floor'](fg_42, T, 'yes') == 430849
        assert ns['goods_liq_floor'](fg_42, T, True) == 376035
        assert ns['goods_liq_floor'](fg_50b, T, True) == 334277
        assert ns['goods_liq_floor'](fg_75b, T, True) == 271640
        assert ns['goods_liq_floor'](fg_50b, T, True) < ns['goods_liq_floor'](fg_42, T, True)
        fg_bleach = {'unit': 'bl1', 'sku': 'G2d703bf8', 'kind': 'goods', 'grade': 'A', 'cost': 11343,
                     'list_price': 24150, 'supplied_at': T - 25 * 3600, 'expires_at': None}
        assert ns['goods_liq_floor'](fg_bleach, T) == 12035
        assert ns['goods_liq_floor'](dict(fg_bleach, grade='B', supplied_at=T - 50 * 3600), T, True) == 9379
        assert ns['goods_liq_floor'](dict(fg_bleach, grade='B', supplied_at=T - 75 * 3600), T, True) == 7660
        gq = {'G4e4eabdb|A': {'price': 454300, 'ts': T, 'by': 'goodscash', 'floor': 430849}}
        assert ns['quote_floor'](gq, 'G4e4eabdb', 'A', T) == 430849
        assert ns['quote_prices'](gq, 'G4e4eabdb', {'A': 501903}, T) == {'A': 454300}
        assert ns['unit_cash'](gq, fg_old, T) == 430849
        assert ns['unit_cash'](gq, fg_new, T) is None
        assert ns['unit_cash'](gq, dict(fg_old, cost=450000), T) > 430849                             # max(quote_floor, liq_floor)
    print('quote block ok')


if __name__ == '__main__':
    main()
