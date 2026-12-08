"""Format verified customer facts; no market calls, tool code, reservations or signing."""
from datetime import datetime, timezone, timedelta
import math

from strategy.economy import GRADE_FRESH_SECONDS


def number(value):
    return type(value) in (int,float) and math.isfinite(value)


def offers(stock, terms, data, now, ready):
    terms={t.get('unit_id'):t for t in terms if isinstance(t,dict)} if isinstance(terms,list) else {}
    offset=data.get('market_clock',{}).get('local_minus_market_seconds')
    result=[]
    for unit in stock:
        term=terms.get(unit.get('id'),{})
        stamp=unit.get('grade_observed_at')
        fresh=number(stamp) and 0<=now-stamp<=GRADE_FRESH_SECONDS
        price=term.get('opening_price',term.get('price_floor'))
        floor=term.get('price_floor')
        priced=(ready and fresh and type(price) is int and type(floor) is int and price>=floor>0)
        row={'unit_id':unit.get('id'),'sku':unit.get('sku'),
             'name':unit.get('product',{}).get('name') or unit.get('name') or unit.get('sku'),
             'quantity':1,'grade':unit.get('grade'),'current_terms':bool(priced),
             'price_credits':price if priced else None,
             'warranty_hours':term.get('warranty_hours') if priced else None,
             'kind':unit.get('kind'),'remaining_seconds':None,'expiry_kst':None}
        expires=unit.get('expires_at')
        if unit.get('kind')=='food' and number(expires):
            row['remaining_seconds']=max(0,int(expires-now))
            if number(offset):
                try:
                    row['expiry_kst']=datetime.fromtimestamp(expires-offset,timezone(timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST')
                except (OverflowError,OSError,ValueError):
                    pass
        result.append(row)
    return result


def render(rows):
    lines=['문의하신 품목과 관련해 확인된 재고입니다. 실제 규격·등급을 확인해 주세요.']
    for row in rows:
        price=f"판매가 {row['price_credits']:,} 크레딧" if row.get('current_terms') else '현재 가격 재확인 중'
        grade=str(row.get('grade') or '미확인')
        parts=[str(row['name']),f"상품코드 {row['sku']}",f"{row.get('quantity',1)}개",f'현재 등급 {grade}',price]
        if row.get('kind')=='food':
            seconds=row.get('remaining_seconds')
            if type(seconds) is int:
                if seconds<=0:parts.append('소비기한 경과 · 판매 불가')
                else:
                    hours,minutes=divmod(seconds//60,60)
                    parts.append(f'소비기한 약 {hours}시간 {minutes}분 남음')
                    if row.get('expiry_kst'):parts.append('기한 '+row['expiry_kst'])
            else:parts.append('소비기한 미확인')
        elif row.get('kind')=='goods':parts.append('소비기한 적용 없음')
        warranty=row.get('warranty_hours')
        parts.append('보증 없음' if warranty==0 else f'보증 {warranty}시간' if type(warranty) is int else '보증 조건 재확인 중')
        lines.append(' | '.join(parts))
    if not all(r.get('current_terms') for r in rows):
        lines.append('마지막 조회 기준이며 현재 등급·가격을 갱신 중입니다. 아직 결제서는 발급하지 않았습니다.')
    else:lines.append('구매자 수수료는 별도입니다. 결제서 발급 직전에 재고와 조건을 다시 검사합니다.')
    return '\n'.join(lines)
