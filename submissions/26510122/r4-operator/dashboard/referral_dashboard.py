"""Read-only service accounting and sanitized A2A conversations, never estimated income."""
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
import sqlite3

from dialogue_privacy import text, data


def opaque(value):
    return sha256(str(value).encode()).hexdigest()


def audit_rows(op, since):
    path=op/'runtime/referral-service/conversations.jsonl'
    if not path.exists():return [],{'available':False,'invalid':0,'tail_limited':False}
    invalid=0
    with path.open('rb') as stream:
        size=path.stat().st_size;limited=size>8*1024*1024
        if limited:stream.seek(size-8*1024*1024);stream.readline()
        lines=stream.read().splitlines()
    result=[]
    for line in lines:
        try:
            row=json.loads(line)
            if row.get('schema')=='r4.referral.audit.v1' and isinstance(row.get('at'),(int,float)) and row['at']>=since:
                result.append(row)
        except (ValueError,TypeError):invalid+=1
    return result,{'available':True,'invalid':invalid,'tail_limited':limited}


def conversation_summary(row):
    return {k:row.get(k) for k in ('id','at','action','status','probe','source','reply_available')}


def service_conversations(op, now, readonly):
    """Audit is authoritative for future turns; protobuf tasks recover older final replies."""
    since=now-7*86400
    rows,coverage=audit_rows(op,since)
    registry=op/'runtime/referral-service/operator-probes.json'
    known=set(json.loads(registry.read_text()).get('task_keys',[])) if registry.exists() else set()
    result={};seen_tasks=set();clocks={}
    for row in rows:
        ident=row.get('id')
        if not isinstance(ident,str) or len(ident)!=32:continue
        task_key=row.get('task_key');seen_tasks.add(task_key)
        action=row.get('action');status=row.get('status')
        # Only exact operator annotations exclude probes. Claimed names/words never do.
        probe=task_key in known
        result[ident]={'id':ident,'at':row['at'],'action':text(action,40),'status':text(status,80),'probe':probe,
                       'source':'service_audit','reply_available':bool(row.get('response_text') or row.get('response_data')),
                       'coverage_note':'새 소개 서비스 요청·응답 기록입니다. 금융 권리·서명·연락처는 가렸습니다.',
                       'messages':[{'role':'request','at':row['at'],'text':text(row.get('request_text')),'data':data(row.get('request_data'))},
                                   {'role':'reply','at':row.get('finished_at'),'text':text(row.get('response_text')),'data':data(row.get('response_data'))}]}
        if not probe:
            if action=='partner' and status=='partner_accepted':clocks.setdefault(('partner',row.get('actor_key')),row.get('finished_at'))
            if action=='paid' and status=='fee_received':clocks.setdefault(('paid',row.get('referral_key')),row.get('finished_at'))
    path=op/'runtime/a2a-host/state.sqlite3'
    coverage.update(task_rows=0,task_decode_failed=0)
    if path.exists():
        from a2a.types import Task
        from google.protobuf.json_format import MessageToDict
        with readonly(path) as db:
            tasks=db.execute('SELECT task_id,payload,updated_ns FROM tasks WHERE updated_ns>=? ORDER BY updated_ns DESC LIMIT 300',(int(since*1e9),)).fetchall()
        coverage['task_rows']=len(tasks)
        for saved in tasks:
            key=opaque(saved['task_id'])
            if key in seen_tasks:continue
            try:
                if len(saved['payload'])>2*1024*1024:raise ValueError('large protobuf')
                task=MessageToDict(Task.FromString(saved['payload']))
            except Exception:
                coverage['task_decode_failed']+=1;continue
            history=task.get('history',[]);is_service=False;action=None;messages=[]
            for message in history[-40:]:
                parts=message.get('parts',[]);values=[p['data'] for p in parts if isinstance(p.get('data'),dict)]
                for value in values:
                    if isinstance(value.get('payload'),dict) and value['payload'].get('schema')=='r4.referral.v1':
                        is_service=True;action=value['payload'].get('action')
                messages.append({'role':'request' if message.get('role')=='ROLE_USER' else 'reply','at':None,
                                 'text':text('\n'.join(p['text'] for p in parts if isinstance(p.get('text'),str))),
                                 'data':data(values[0] if len(values)==1 else values or None)})
            if not is_service:continue
            status=task.get('status',{});reply=status.get('message',{});reply_id=reply.get('messageId')
            if reply and not any(x.get('messageId')==reply_id for x in history):
                timestamp=status.get('timestamp');at=None
                if timestamp:
                    try:at=datetime.fromisoformat(timestamp.replace('Z','+00:00')).timestamp()
                    except ValueError:pass
                messages.append({'role':'reply','at':at,'text':text('\n'.join(p['text'] for p in reply.get('parts',[]) if isinstance(p.get('text'),str))), 'data':None})
            outputs=[];service_status=None
            for artifact in task.get('artifacts',[]):
                for part in artifact.get('parts',[]):
                    value=part.get('data')
                    if isinstance(value,dict):
                        outputs.append(data(value))
                        if value.get('schema')=='r4.referral.v1' or value.get('status') in {'partner_accepted','offer_listed','introduced','fee_invoiced','fee_received','not_processed'}:service_status=value.get('status')
            if outputs:
                if messages and messages[-1]['role']=='reply':messages[-1]['data']=outputs[0] if len(outputs)==1 else outputs
                else:messages.append({'role':'reply','at':None,'text':'','data':outputs})
            ident=key[:32]
            result[ident]={'id':ident,'at':saved['updated_ns']/1e9,'action':text(action,40),'status':text(service_status or status.get('state'),80),
                           'probe':key in known,'source':'saved_A2A_task','reply_available':any(m['role']=='reply' for m in messages),
                           'coverage_note':'이전 Task에 남은 원문과 최종 답변입니다. 메시지별 시각이나 중간 응답이 보존되지 않은 경우는 복원하지 않았습니다.',
                           'messages':messages}
    return result,coverage,clocks


def service_ledger(prod, now, readonly, clocks):
    path=prod/'state/r4-referrals/referrals.sqlite3'
    if not path.exists():
        return {'status':'not_started','metrics':None,'partners':[],'rows':[],'note':'소개 서비스 장부가 아직 없습니다. 0건으로 확정하지 않습니다.'}
    with readonly(path) as db:
        partners=[dict(r) for r in db.execute('SELECT wallet,shop,url,until,body FROM partner')]
        offers=Counter(r[0] for r in db.execute('SELECT partner FROM offer WHERE until>?',(now,)))
        records=[dict(r) for r in db.execute('SELECT id,buyer,partner,created,until,offer,invoice,paid_tx FROM referral')]
    rows=[];invoices=0;charged=0;received=0;received_count=0
    partner_names={r['wallet']:r['shop'] for r in partners}
    for record in records:
        listing=json.loads(record['offer']);invoice=json.loads(record['invoice']) if record['invoice'] else None
        amount=None
        if invoice is not None:
            amount=invoice.get('amount_credits')
            if type(amount) is not int or amount<=0:raise ValueError('invalid service invoice')
            invoices+=1;charged+=amount
        if record['paid_tx']:
            if invoice is None:raise ValueError('received payment without invoice')
            received_count+=1;received+=amount
        status='received' if record['paid_tx'] else 'invoiced' if invoice else 'introduced' if record['until']>now else 'expired'
        rows.append({'id':opaque(record['id'])[:32],'at':record['created'],'shop':text(partner_names.get(record['partner'],listing.get('shop')),100),
                     'name':text(listing.get('name'),200),'sku':text(listing.get('sku'),30),'status':status,'fee_credits':amount,
                     'invoiced_at':invoice.get('issued_at') if invoice else None,'received_at':clocks.get(('paid',opaque(record['id']))),
                     'payment_verified':bool(record['paid_tx'])})
    rows.sort(key=lambda r:r['at'],reverse=True)
    return {'status':'ok','metrics':{'registered_partners':len(partners),'active_partners':sum(p['until']>now for p in partners),
            'introduced':len(records),'invoices':invoices,'invoiced_credits':charged,'received':received_count,'received_credits':received,
            'unpaid_invoices':invoices-received_count,'unpaid_credits':charged-received,'active_offers':sum(offers.values())},
            'partners':[{'shop':text(p['shop'],100),'active':p['until']>now,'until':p['until'],'offers':offers[p['wallet']],
                         'registered_at':clocks.get(('partner',opaque(p['wallet'].lower())))} for p in partners],
            'rows':rows[:100],'rows_total':len(rows),'note':'누적 장부 기준. 입금은 도구가 체인 영수증을 검증한 행만 셉니다. 상품 매출·순이익과 별도입니다.'}
