from pathlib import Path
p=Path("measure.py")
s=p.read_text()
s=s.replace("if not now-7*DAY<d.get('ts',0)<=now: continue","if not now-7*DAY<d.get('ts',0)<=now: continue")
s=s.replace("if 0<=t['ts']-d['ts']<=8","if 0<=t['ts']-d['ts']<=20 and (not d.get('th') or hashlib.sha256(t.get('text','')[:300].encode()).hexdigest()[:24]==d['th'])")
s=s.replace("stats[k]['requests6']+=1","stats[k]['requests6']+=r.get('count',1)\n            if r.get('unavailable'): stats[k]['stockout6']+=1")
s=s.replace("visits[r['customer']].append({x:r.get(x) for x in ('ts','sku','grade','alternatives','offered','settled')})","""events=visits[r['customer']]
                match=next((e for e in events if e['ts']==r['ts']),None)
                if match is None:
                    match={'ts':r['ts']}
                    events.append(match)
                match.setdefault('requests',[]).append({x:r.get(x) for x in ('sku','grade','alternatives','offered','settled')})""")
s=s.replace('now-600<t<now+3600','now<=t<now+3600')
s=s.replace("paid={}","paid={p['unit']:p for p in read('old',{}).get('settled',[]) if p['ts']>=time.time()-7*DAY}")
s=s.replace("if r.get('grade') and r['ts']<=now:", "if r.get('grade') and now-3*DAY<=r['ts']<=now:")
s=s.replace("if not a: continue","if not a or not previous and e['action']!='look': continue")
s=s.replace("if '→' in s or '후보' in s or '비교' in s","if any(word in s for word in ('→','후보','비교','개추정','개견적','미충족','후속시','하단','마감수요'))")
s=s.replace("hypothesis=None","hypothesis='동시 변경 영향 미분리'")
s=s.replace("complete<stop or", "complete<stop or")
s=s.replace("t0=time.monotonic()","t0=time.monotonic()")
s=s.replace("if changed and win and win!=prev.get('window'):","if changed and win and win!=prev.get('window') and now<END:")
s=s.replace("for x in lots: held[key(x)]+=0","""for x in lots:
        held[key(x)]+=0
        stats[key(x)]['lot_unmet']=x.get('unmet',0)
    for r in read('requests',{}).get('requests',[]):
        if r.get('grade') in ('A','B','C') and r.get('sku'): held[key(r)]+=0""")
s=s.replace("info=dict(ts=now","info=dict(ts=now")
s=s.replace("ms=round(1000*(time.monotonic()-t),2)","ms=round(1000*(time.monotonic()-t),2),pipeline_ms=round(1000*(time.monotonic()-t0),2)")
s=s.replace("if not available[sku]: mismatches.append(sku)","""if not available[sku] and not any(word in text for word in ('품절','재고 없음','매진')): mismatches.append(sku)
                for grade,amount in re.findall(sku+r'[^G\\n]{0,12}?([ABC])(?:등급)?[^0-9\\n]{0,6}([\\d,]+)크레딧',text):
                    actual={prices.get(u['unit'],{}).get('price') for u in stock if u['sku']==sku and u['grade']==grade}
                    if amount.replace(',','').isdigit() and int(amount.replace(',','')) not in actual:
                        mismatches.append(sku+'/'+grade)""")
s=s.replace("if win", "if win")
s=s.replace("if not name or p['ts']<=now-7*DAY: continue","if not name or p['ts']<=now-7*DAY: continue")
p.write_text(s)
p=Path('runner.py')
s=p.read_text().replace("previous=C/'previous.json',","previous=C/'previous.json',old=C/'memory.json',")
s=s.replace("for p in INPUTS.values()", "for k,p in INPUTS.items() if k not in ('old','previous','grades','predictions','errors')")
s=s.replace("if win and win!=prev.get('win'):","if win and win!=prev.get('win') and now<1797260340:")
p.write_text(s)
