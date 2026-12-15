"""Read-only market observations. Writes only its own monitoring cache/reports; no trading commands."""
import datetime,json,os,pathlib,shutil,sys,time,urllib.request
ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import price_snapshot as ps
import price_refresh_hook as hook
HERE=pathlib.Path(__file__).resolve().parent
STATE=HERE/'last-success.json'

def summarize(rows,aliases,after):
    sales=[r for r in rows if r.get('kind')=='settle' and r.get('round')==4
           and r.get('data',{}).get('shop') in aliases]
    fresh=[r for r in sales if after is not None and r['seq']>after]
    visible=[r['data']['amount'] for r in fresh if type(r.get('data',{}).get('amount'))is int]
    return sales,fresh,sum(visible),len(fresh)-len(visible)

def inquiry_summary(rows, excluded_scopes, after):
    """One recorded handler call = one turn; opaque task scope = one conversation."""
    from ops_memory import redact
    def text(value):
        return ' '.join(redact(str(value or '')).replace('@','＠').replace('`','').split())[:100]
    incoming=[x for x in rows if x.get('source')=='official_handler_call'
              and x.get('id','').startswith('handler_in:') and x.get('scope')
              and x['scope'] not in excluded_scopes]
    outcomes={x['payload'].get('answers'):x['payload'] for x in rows
              if x.get('kind')=='handler_outcome' and x.get('source')=='official_handler_call'}
    by_scope={x['scope']:x for x in incoming}
    fresh=[x for x in incoming if after is not None and x['seq']>after]
    latest=[]
    for x in sorted(by_scope.values(),key=lambda v:v['seq'],reverse=True)[:3]:
        answer=outcomes.get(x['id'],{})
        latest.append({'at':x['event_at'],'question':text(x['payload'].get('text')) or '[구조화 요청]',
                       'reply':text(answer.get('text')) or '응답 기록 미확인'})
    return {'ok':True,'cursor':max((x['seq'] for x in rows),default=0),
            'turns':len(incoming),'conversations':len(by_scope),
            'new_turns':len(fresh) if after is not None else None,
            'new_conversations_touched':len({x['scope'] for x in fresh}) if after is not None else None,
            'latest':latest}

def collect_inquiries(previous):
    from ops_memory import OpsMemory
    import importlib.util
    memory=OpsMemory(ROOT,read_only=True)
    if memory.fault:raise RuntimeError('inquiry_evidence_unavailable')
    rows=memory.rows()
    spec=importlib.util.spec_from_file_location('sales_report_probe_ids',ROOT/'evaluation/rules-and-traffic-claude/probe_ids.py')
    probes=importlib.util.module_from_spec(spec);spec.loader.exec_module(probes)
    excluded={memory.task_scope(t) for t in probes.probe_task_ids()}
    after=(previous or {}).get('inquiries',{}).get('cursor')
    if after is None and previous and previous.get('checked_at'):
        cutoff=datetime.datetime.fromisoformat(previous.get('inquiries',{}).get('baseline_at') or previous['checked_at']).timestamp()
        after=max((x['seq'] for x in rows if x['observed_at']<=cutoff),default=0)
    return inquiry_summary(rows,excluded,after)

def inquiry_lines(info):
    if not info.get('ok'):
        return ['- 판매 문의: 수집 미확인 — 이번 건수는 확정하지 않고 이전 기준점을 유지합니다.']
    if info['new_turns'] is None:
        lines=['- 판매 문의 최초 집계: 누적 대화 '+str(info['conversations'])+'건 / 메시지 '+str(info['turns'])+'개']
    else:
        lines=['- 직전 점검 이후 판매 문의: '+str(info['new_conversations_touched'])+'개 대화 / 새 메시지 '+str(info['new_turns'])+'개'
               +' (누적 대화 '+str(info['conversations'])+'건)']
    for item in info['latest']:
        at=datetime.datetime.fromtimestamp(item['at']).astimezone().strftime('%m-%d %H:%M')
        lines+=['  - 최근 대화 '+at+' 문의: '+item['question'],'    응답: '+item['reply']]
    return lines

def forum_summary(state, posts, after):
    """Only exact publicly read-back campaign posts count; scans/decisions are not posts."""
    def refs(values):
        return [v.get('seq') if isinstance(v,dict) else v for v in values or []]
    verified={};unconfirmed=0
    for a in state.get('attempts',[]):
        matches=[p for p in posts if p.get('owner')=='kimchyoungman' and p.get('role')=='shop'
                 and p.get('text')==a.get('text') and p.get('thread')==a.get('thread')
                 and refs(p.get('refs'))==refs(a.get('refs'))
                 and (a.get('post_id') is None or p.get('id')==a['post_id'])]
        matches={p['id']:p for p in matches}
        if len(matches)==1:
            p=dict(next(iter(matches.values())),kind=a.get('kind'))
            verified[p['id']]=p
        else:unconfirmed+=1
    ordered=sorted(verified.values(),key=lambda p:(p.get('ts',0),p['id']))
    latest=ordered[-1] if ordered else None
    return {'ok':True,'verified_count':len(ordered),'verified_ids':[p['id'] for p in ordered],
            'new_posts':sum(p.get('ts',0)>after for p in ordered) if after is not None else None,
            'ad_count':sum(p.get('kind')=='ad' for p in ordered),
            'reply_count':sum(p.get('kind')!='ad' for p in ordered),
            'unconfirmed_count':unconfirmed,'latest':latest,'buyer_scan_cursor':state.get('cursor'),
            'last_decision':max(state.get('decisions',[]),key=lambda x:x.get('ts',0),default=None)}

def collect_forum(previous):
    from urllib.parse import urlencode
    state=json.loads((ROOT/'forum_engagement_state.json').read_text(encoding='utf-8'))
    if state.get('schema')!='forum-engagement-v1':raise ValueError('forum_schema')
    posts={};deadline=time.monotonic()+35
    for a in state['attempts']:
        if time.monotonic()>deadline:raise TimeoutError('forum_read_budget')
        cursor=a.get('post_id') or a.get('cursor_before')
        if type(cursor) is not int:raise ValueError('forum_attempt_cursor')
        query={'since':max(1,cursor-1) if a.get('post_id') else max(1,cursor),'limit':100,'role':'shop'}
        with urllib.request.urlopen('https://market.ourolabs.ai/api/forum?'+urlencode(query),timeout=5) as res:
            batch=json.load(res)
        if not isinstance(batch,list):raise ValueError('forum_response')
        for p in batch:
            if p['id'] in posts and any(posts[p['id']].get(k)!=p.get(k) for k in ['owner','role','text','thread','ts']):raise ValueError('conflicting_public_post')
            posts[p['id']]=p
    baseline=(previous or {}).get('forum',{}).get('checked_at') or (previous or {}).get('checked_at')
    after=datetime.datetime.fromisoformat(baseline).timestamp() if baseline else None
    info=forum_summary(state,list(posts.values()),after)
    info['checked_at']=datetime.datetime.now().astimezone().isoformat()
    return info

def forum_lines(info, products):
    from ops_memory import redact
    def clean(s):return ' '.join(redact(str(s or '')).replace('@','＠').replace('`','').split())[:110]
    def stamp(ts):return datetime.datetime.fromtimestamp(ts).astimezone().strftime('%m-%d %H:%M')
    if not info.get('ok'):return ['- 포럼: 공개 게시 확인 미확인 — 조회를 게시 성공으로 세지 않습니다.']
    fresh='최초 집계' if info['new_posts'] is None else '직전 점검 이후 '+str(info['new_posts'])+'건'
    lines=['- 포럼 공개 확인: '+fresh+' / 현 캠페인 '+str(info['verified_count'])+'건 (광고 '+str(info['ad_count'])+'·답글 '+str(info['reply_count'])+')']
    latest=info.get('latest')
    if latest:
        lines+=['  - 최근 게시 '+stamp(latest['ts'])+' #'+str(latest['id'])+': '+clean(latest['text'].split('\n')[0])]
        mentioned=[p for p in products if p.get('sku') and p['sku'] in latest['text']]
        if mentioned:
            import re
            def matches(p):
                rows='\n'.join(line for line in latest['text'].splitlines() if p['sku'] in line)
                price=p.get('price')
                return type(price) in (int,float) and any(re.search(r'(?<![\d,.])'+re.escape(value)+r'(?![\d,.])',rows)
                       for value in (str(price),format(price,','))) and str(p['grade'])+'등급' in rows and p.get('stock',0)>0
            aligned=all(matches(p) for p in mentioned)
            lines+=['  - 최근 글 조건: '+('현재 공개 카드 가격·등급과 일치, 판매가능 재고 있음' if aligned else '현재 공개 카드와 차이 있음 — 확인 필요')]
        uncovered=[p for p in products if p.get('stock',0)>0 and p.get('sku') not in latest['text']]
        if uncovered:lines+=['  - 홍보 범위: 최근 글에 다른 판매 재고 '+str(len(uncovered))+'종은 미포함']
    if info['unconfirmed_count']:lines+=['  - 게시 확인 불명: '+str(info['unconfirmed_count'])+'건 (성공으로 집계하지 않음)']
    decision=info.get('last_decision')
    if decision:lines+=['  - 최근 게시 보류 판단 '+stamp(decision['ts'])+': '+clean(decision['reason'])]
    return lines

def run():
    HERE.mkdir(parents=True,exist_ok=True)
    lock=HERE/'monitor.lock'
    try: fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    except FileExistsError:return '판매 점검: 이전 점검이 진행 중이라 중복 실행하지 않았습니다.'
    try:
        cache=HERE/ps.LEDGER_CACHE
        if not cache.exists():
            seed=ROOT/ps.LEDGER_CACHE
            d=json.loads(seed.read_text(encoding='utf-8'))
            assert d['rows'][0]['seq']==1 and d['complete'] and not d['gaps'] and not d['link_breaks']
            shutil.copyfile(seed,cache)
        previous=json.loads(STATE.read_text(encoding='utf-8'))if STATE.exists()else None
        try:
            inquiries=collect_inquiries(previous)
        except Exception:
            old=(previous or {}).get('inquiries',{})
            inquiries={'ok':False,'cursor':old.get('cursor'),
                       'baseline_at':old.get('baseline_at') or (previous or {}).get('checked_at')}
        try:
            forum=collect_forum(previous)
        except Exception:
            forum={'ok':False,'checked_at':(previous or {}).get('forum',{}).get('checked_at') or (previous or {}).get('checked_at')}
        ledger=ps.collect_ledger(str(HERE),hook._ledger_fetch,'https://market.ourolabs.ai/api/ledger',500,30)
        if not(ledger.get('complete') and not ledger.get('error')and not ledger.get('gaps')and not ledger.get('link_breaks')and not ledger.get('conflicts')):
            return '판매 점검: 실거래 원장 수집을 완료하지 못했습니다. 판매 0건으로 처리하지 않았으며 이전 성공 기준점을 유지합니다.\n'+'\n'.join(inquiry_lines(inquiries)+forum_lines(forum,[]))
        gen=json.loads((ROOT/'evaluation/forum-engagement-claude/generation.json').read_text(encoding='utf-8'))
        aliases={'kimchyoungman',gen['public_url']}
        for row in ledger['rows']:
            d=row.get('data',{})
            if row.get('kind')=='join'and row.get('round')==4 and d.get('name')=='kimchyoungman'and d.get('role')=='shop'and isinstance(d.get('url'),str):aliases.add(d['url'])
        sales,fresh,amount,unknown=summarize(ledger['rows'],aliases,previous.get('cursor')if previous else None)
        now=datetime.datetime.now().astimezone();report={'checked_at':now.isoformat(),'cursor':ledger['cursor'],'settlements':len(sales),'new_settlements':len(fresh)if previous else None,'new_visible_amount_credits':amount,'new_sealed_or_unknown_amount_count':unknown,'aliases':sorted(aliases),'settle_seqs':[r['seq']for r in sales]}
        try:
            with urllib.request.urlopen(gen['public_url']+'/.well-known/agent-card.json',timeout=15)as res:card=json.load(res)
            products=[{'sku':p.get('sku'),'name':p.get('name'),'price':p.get('price'),'stock':p.get('stock'),'grade':p.get('grade')}for p in card.get('products',[])]
            report.update(public_ok=True,products=products)
        except Exception as e:report.update(public_ok=False,public_error=type(e).__name__,products=[])
        try:
            policy=json.loads((ROOT/'adaptive_price_proposal.json').read_text(encoding='utf-8'))
            release=json.loads((ROOT/'evaluation/market-pricing-claude/SNAPSHOT_ACTIVATION.json').read_text(encoding='utf-8'))
            report['automatic_policy_ok']=release.get('accepted')is True and release.get('generation_only')is False and policy.get('status')=='accepted'and 0<=time.time()-policy['generated_at']<=3600
            report['automatic_policy_age_minutes']=round((time.time()-policy['generated_at'])/60,1)
        except Exception:report['automatic_policy_ok']=False
        report['inquiries']=inquiries
        report['forum']=forum
        ps.atomic_write(str(HERE/('report-'+now.strftime('%Y%m%dT%H%M%S')+'.json')),report)
        ps.atomic_write(str(STATE),report)
        lines=['**상점 판매 점검 · '+now.strftime('%m-%d %H:%M')+'**']
        if previous:
            lines+=['- 직전 점검 이후 신규 정산: '+str(len(fresh))+'건 / 누적 '+str(len(sales))+'건']
            if fresh:lines+=['- 신규 거래 공개 금액 합계: '+format(amount,',')+' credits'+(' / 금액 비공개·미확인 '+str(unknown)+'건'if unknown else '')+' (순이익 아님)']
        else:lines+=['- 최초 기준점: 자체 판매 정산 누적 '+str(len(sales))+'건']
        lines+=inquiry_lines(inquiries)
        lines+=['- 공개 접속: '+('정상'if report['public_ok']else'실패 — 확인 필요')]
        for p in report['products']:
            label='총각김치'if p['sku']=='G02f9f99c'else'크리넥스'if p['sku']=='Ge7c7a1f6'else p['sku']
            lines+=['- '+str(label)+': '+str(p['price'])+' credits / '+str(p['grade'])+'등급 / 공개 판매가능 '+str(p['stock'])+'개']
        lines+=forum_lines(forum,report['products'])
        lines+=['- 자동 가격: '+('유효'if report['automatic_policy_ok']else'오류 또는 오래됨 — 확인 필요')]
        lines+=['- 원장 확인 범위: 1~'+str(ledger['cursor'])+'번. 문의·서명·매입은 판매로 세지 않습니다.']
        return '\n'.join(lines)
    finally:
        os.close(fd);lock.unlink(missing_ok=True)
if __name__=='__main__':
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    try: print(run())
    except Exception as e:print('판매 점검 실패: '+type(e).__name__+'. 판매 0건으로 단정하지 않았습니다. 거래·설정은 변경하지 않았습니다.');raise
