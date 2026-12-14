'use client';
// 고객: clickable KPIs that filter, one toolbar (search / filter / sort / result count) bound to the table, a detail panel
// with the conversation. The KPIs count all customers; the list is the most recent ones the desk sends.
import React, {useEffect, useState} from 'react';
import {Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis} from 'recharts';
import {useDesk, useRoute} from '@/lib/store';
import {cn, deskCall, hhmm, md, num, pct, pid, pname, rel} from '@/lib/util';
import {Badge, Button, Card, Chip, Count, DataTable, ErrorLine, KV, Kpi, Note, Row, Search, Section, Select, Skeleton, Sub, Td, Toolbar} from '@/components/ui';
import {AX, GRID, Tip} from '@/components/chart';
import {PageHead, Stale, WithDetail, refocus} from '@/components/shell';

const TIER: Record<string, string> = {regular: '단골', returning: '재방문', new: '신규', at_risk: '이탈 위험', lost: '이탈', shop: '가게'};
const affn = (a: any) => (a == null || isNaN(a) ? '-' : (a > 0 ? '+' : a < 0 ? '−' : '') + Math.abs(+a).toFixed(2));
const CF: Record<string, [string, (r: any) => any]> = {all: ['전체', () => true], paid: ['결제서 받은 고객', r => r.checkouts > 0], open: ['미해결', r => r.open_issue],
  repeat: ['같은 답 반복', r => r.repeats > 0], risk: ['이탈 위험', r => r.tier === 'at_risk' || r.tier === 'lost'], nopay: ['결제서 없이 대화', r => !r.checkouts && r.msgs > 1], back: ['다시 온 손님', r => r.convs > 1]};
const CS: [string, string][] = [['recent', '최근 활동순'], ['aff', '호감 낮은순'], ['convs', '대화 많은 순'], ['msgs', '메시지 많은 순']];

export default function Customers() {
  const {st, go} = useRoute();
  const C = useDesk('customers'), c = C.data;
  const close = () => { const s = st.sel; go({sel: ''}, true); refocus(s) };
  return <WithDetail detail={st.sel ? <Detail who={st.sel} row={c?.list.find((x: any) => x.who === st.sel)} /> : null} title={st.sel ? pname(st.sel) : ''} onClose={close}>
    <div className="grid gap-5">
      <PageHead title="고객" desc={c?.summary.profiles_at ? `호감도와 등급 ${c.summary.profiles_at}` : undefined}
        onRefresh={C.reload} busy={C.loading} asOf={c?.ts ? `데이터 ${hhmm(c.ts)} 기준` : ''} />
      <Stale entries={[C]} onRetry={C.reload} />
      {!c ? (C.error ? <ErrorLine error={C.error} onRetry={C.reload} /> : <Skeleton rows={8} />) : <Body c={c} />}
    </div>
  </WithDetail>;
}

function Body({c}: {c: any}) {
  const {st, go} = useRoute();
  const sm = c.summary, L: any[] = c.list, q = st.q.trim().toLowerCase(), cnt = (k: string) => L.filter(CF[k][1]).length;
  const rows = L.filter((CF[st.f] || CF.all)[1]).filter(r => !q || (r.who + ' ' + (r.last_text || '')).toLowerCase().includes(q));
  rows.sort(st.s === 'aff' ? (a, b) => (a.affinity ?? 9) - (b.affinity ?? 9) || b.last - a.last : st.s === 'convs' ? (a, b) => b.convs - a.convs || b.last - a.last
    : st.s === 'msgs' ? (a, b) => b.msgs - a.msgs || b.last - a.last : (a, b) => b.last - a.last);
  const n = Math.max(25, +st.n || 25), shown = rows.slice(0, n);
  const pick = (f: string) => go({f: st.f === f ? 'all' : f, n: '25'});
  const reset = () => go({f: 'all', q: '', n: '25'});
  const partial = L.length < sm.customers;
  return <>
    <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
      <Kpi label="전체 고객" value={num(sm.customers) + '명'} sub={`오늘 ${num(sm.today)}명`} onClick={() => go({f: 'all', n: '25'})} on={st.f === 'all'} />
      <Kpi label="결제서 받은 고객" value={num(sm.bought) + '명'} sub={`전체의 ${pct(sm.bought, sm.customers, 0)}${partial ? `, 목록 ${num(cnt('paid'))}명` : ''}`} onClick={() => pick('paid')} on={st.f === 'paid'} />
      <Kpi label={`같은 답 반복${partial ? ` (최근 ${num(L.length)}명)` : ''}`} value={num(cnt('repeat')) + '명'} sub="같은 답장을 연달아 받은 고객" onClick={() => pick('repeat')} on={st.f === 'repeat'} tone={cnt('repeat') ? 'warn' : undefined} />
      <Kpi label={`미해결 문제${partial ? ` (최근 ${num(L.length)}명)` : ''}`} value={num(cnt('open')) + '명'} sub={`서버 집계 ${num(sm.open_issues)}건`} onClick={() => pick('open')} on={st.f === 'open'} tone={cnt('open') ? 'neg' : undefined} />
    </div>
    <CustomerHealth />
    <Card title={partial ? `최근 활동 고객 ${num(L.length)}명` : `고객 ${num(L.length)}명`}
      desc={partial ? `전체 ${num(sm.customers)}명 중` : sm.affinity_avg != null ? `평균 호감 ${affn(sm.affinity_avg)} (−1 ~ +1, 서버 계산)` : undefined}
      bodyClass="grid gap-3">
      <Toolbar count={<Count shown={rows.length} total={L.length} unit="명" filtered={st.f !== 'all' || !!q} onReset={reset} />}>
        <Search value={st.q} onChange={q => go({q, n: '25'})} placeholder="고객 이름이나 요청 검색" />
        <Select label="필터" value={st.f} onChange={f => go({f, n: '25'})} options={Object.entries(CF).map(([k, [l]]) => [k, k === 'all' ? '모든 고객' : `${l} ${cnt(k)}`])} />
        <Select label="정렬" value={st.s} options={CS} onChange={s => go({s})} />
      </Toolbar>
      {st.f !== 'all' && <div className="flex flex-wrap gap-2"><Chip on onClick={() => go({f: 'all', n: '25'})}>{CF[st.f]?.[0]} {num(rows.length)}명 ×</Chip>
        </div>}
      <DataTable head={[['고객'], ['최근 요청'], ['결제서', 'hidden md:table-cell'], ['확인할 문제'], ['최근 활동', 'text-right']]}
        empty={<>조건에 맞는 고객이 없습니다. <Button variant="link" onClick={reset}>필터 초기화</Button></>}>
        {shown.map(r => <Row key={r.who} id={r.who} sel={st.sel} onOpen={id => go({sel: st.sel === id ? '' : id}, true)}>
          <Td className="whitespace-nowrap"><span className="font-medium">{pname(r.who)}</span> <span className="font-mono text-xs text-muted-foreground">#{pid(r.who)}</span>
            <Sub>{r.tier ? (TIER[r.tier] || r.tier) + ', ' : ''}호감 {affn(r.affinity)}, 대화 {r.convs}번</Sub></Td>
          <Td className="min-w-[240px] max-w-[420px]"><span className="clamp1" title={r.last_text || ''}>{r.last_text || ''}</span></Td>
          <Td className="hidden whitespace-nowrap md:table-cell">{r.checkouts ? `${r.checkouts}장 발급` : <span className="text-muted-foreground">없음</span>}</Td>
          <Td><div className="flex flex-wrap gap-1">{r.open_issue && <Badge tone="fail">미해결</Badge>}{r.repeats > 0 && <Badge tone="warn">같은 답 {r.repeats}번</Badge>}
            {(r.tier === 'at_risk' || r.tier === 'lost') && <Badge tone="warn">{TIER[r.tier]}</Badge>}</div></Td>
          <Td className="text-right whitespace-nowrap tnum text-muted-foreground">{rel(r.last)}</Td>
        </Row>)}
      </DataTable>
      {rows.length > n && <div className="flex justify-center"><Button onClick={() => go({n: String(n + 25)})}>{Math.min(25, rows.length - n)}명 더 보기 ({num(rows.length - n)}명 남음)</Button></div>}
      <Note>결제서 = 발급 건수</Note>
    </Card>
  </>;
}

function CustomerHealth() {
  const A = useDesk('analytics?days=7');
  const ch = A.data?.customer_health;
  if (!ch) return null;
  const tierEntries = Object.entries(ch.tiers || {}).filter(([, n]: any) => n > 0).sort((a: any, b: any) => b[1] - a[1]);
  const tierTotal = Math.max(1, tierEntries.reduce((s, [, n]: any) => s + n, 0));
  const bins: any[] = ch.affinity_bins || [];
  const hasAff = bins.some(b => b.count > 0);
  if (!tierEntries.length && !hasAff) return null;
  const tColor = (k: string) => k === 'regular' ? 'var(--success)' : k === 'returning' ? 'var(--chart-us)' : (k === 'at_risk' || k === 'lost') ? 'var(--destructive)' : 'var(--chart-other)';
  return <div className="grid gap-4 xl:grid-cols-12">
    <Card className="xl:col-span-6" title="고객 등급 구성" desc={`재방문율 ${ch.repeat_rate_pct ?? 0}% · 재방문 고객 ${num(ch.returning)}명`}>
      {tierEntries.length ? <ul className="grid gap-2.5">
        {tierEntries.map(([k, n]: any) => <li key={k} className="grid grid-cols-[84px_1fr_72px] items-center gap-3 text-sm">
          <span className="font-medium">{TIER[k] || k}</span>
          <span className="h-2.5 overflow-hidden rounded-full bg-muted"><span className="block h-full rounded-full" style={{width: `${(100 * n / tierTotal).toFixed(1)}%`, background: tColor(k)}} /></span>
          <span className="text-right tnum">{num(n)}명 <span className="text-xs text-muted-foreground">{pct(n, tierTotal, 0)}</span></span>
        </li>)}
      </ul> : <Note>등급 집계 없음</Note>}
    </Card>
    <Card className="xl:col-span-6" title="호감도 분포 (−1.0 ~ +1.0)" desc={ch.affinity_avg != null ? `평균 호감 ${affn(ch.affinity_avg)}` : undefined}>
      {hasAff ? <div className="h-[175px]"><ResponsiveContainer>
        <BarChart data={bins} margin={{top: 6, right: 8, left: 0, bottom: 0}}>
          <CartesianGrid {...GRID} />
          <XAxis dataKey="label" {...AX} />
          <YAxis {...AX} width={28} allowDecimals={false} />
          <Tooltip cursor={{fill: 'var(--muted)'}} content={<Tip title={(_, p) => `${p.label} (${p.range})`} rows={p => [['고객 수', `${num(p.count)}명`]]} />} />
          <Bar dataKey="count" radius={[5, 5, 0, 0]} maxBarSize={36} isAnimationActive={false}>
            {bins.map((b, i) => <Cell key={b.label} fill={i <= 1 ? 'var(--destructive)' : i === 2 ? 'var(--chart-other)' : 'var(--chart-us)'} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer></div> : <Note>호감도 데이터 없음</Note>}
    </Card>
  </div>;
}

const CLAIM: Record<string, [string, any]> = {open: ['미확인', 'neutral'], unconfirmed: ['미확인', 'neutral'], unverified: ['미확인', 'neutral'], pending: ['미확인', 'neutral'], new: ['미확인', 'neutral'],
  confirmed: ['확인', 'primary'], acknowledged: ['확인', 'primary'], ack: ['확인', 'primary'], resolved: ['해결', 'ok'], done: ['해결', 'ok'], closed: ['해결', 'ok'], expired: ['만료', 'warn']};
const untilOk = (u: any) => { if (u == null || u === '') return true; const t = typeof u === 'number' ? u * (u < 1e12 ? 1000 : 1) : Date.parse(String(u).replace(' ', 'T')); return isNaN(t) || t > Date.now() };
const ISSUE: Record<string, string> = {complaint: '불만', question: '문의', refund: '환불'};
const issueText = (o: any) => typeof o === 'string' ? o : <>{o.kind && <b className="font-medium">{ISSUE[o.kind] || o.kind}: </b>}{o.text || JSON.stringify(o)}{o.since && <span className="text-muted-foreground"> ({o.since}부터)</span>}</>;
const CACHE: Record<string, any> = {};

function Detail({who, row}: {who: string; row?: any}) {
  const r = row || {who};
  const [cd, setCd] = useState<any>(CACHE[who] || 'loading');
  useEffect(() => {
    if (CACHE[who]) return setCd(CACHE[who]);
    setCd('loading');
    let live = true;
    deskCall('customers?who=' + encodeURIComponent(who)).then(x => (CACHE[who] = x), e => ({error: e.message || String(e)})).then(x => live && setCd(x));
    return () => { live = false };
  }, [who]);
  const head = <KV rows={[['대화', `${r.convs ?? '-'}번, ${r.days ?? '-'}일에 걸쳐`], ['메시지', `${r.msgs ?? '-'}개`], ['결제서 발급', r.checkouts ? r.checkouts + '장' : '없음'],
    ['처음과 최근', `${r.first ? md(r.first) : '-'} ~ ${r.last ? md(r.last) : '-'}`]]} />;
  if (cd === 'loading') return <>{head}<Skeleton rows={6} /></>;
  if (cd.error) return <>{head}<p className="text-sm text-destructive">대화를 읽지 못했습니다: {cd.error}</p></>;
  const mood = cd.mood?.word && untilOk(cd.mood.until) ? cd.mood : null, claims: any[] = cd.claims || [], ms: any[] = cd.messages || [];
  let task = '', k = 0, prev = '';
  return <>
    {head}
    {(cd.open_issue || r.repeats > 0) && <Section title="확인할 문제">
      {cd.open_issue && <p className="text-sm"><Badge tone="fail">미해결</Badge> {issueText(cd.open_issue)}</p>}
      {r.repeats > 0 && <p className="text-sm"><Badge tone="warn">같은 답 {r.repeats}번</Badge> 연달아 같은 답장을 보냈습니다. 아래 대화에서 점선으로 표시됩니다.</p>}
    </Section>}
    {(cd.affinity != null || cd.tier || cd.card || claims.length > 0 || mood) && <Section title="손님 기억 (서버 계산, 읽기 전용)">
      <KV rows={[['등급', TIER[cd.tier] || cd.tier || '-'], ['호감', <>{affn(cd.affinity)} <span className="text-muted-foreground">(−1 ~ +1)</span></>], ['기분', mood ? mood.word : null]]} />
      {cd.card && <p className="rounded-md bg-muted px-3 py-2 text-[13px]">{cd.card}</p>}
      {claims.length > 0 && <ul className="divide-y text-sm">{claims.slice().reverse().map((x, i) => {
        const [l, t] = x.until && !untilOk(x.until) && !/resolved|done|closed/.test(x.status) ? CLAIM.expired : CLAIM[String(x.status || 'open').toLowerCase()] || [String(x.status), 'neutral'];
        return <li key={i} className="flex gap-2 py-2"><Badge tone={t}>{l}</Badge><span>{x.text || ''}</span></li> })}</ul>}
    </Section>}
    <Section title={`대화 전체 (${ms.length}개 메시지)`}>
      {ms.length ? <div className="grid gap-2">{ms.map((m, i) => {
        const sep = m.task !== task ? <p key={'s' + i} className="pt-2 text-center text-xs text-muted-foreground">대화 {++k}, {md(m.ts)}</p> : null;
        const same = m.task === task && m.reply && m.reply === prev; task = m.task; prev = m.reply;
        return <React.Fragment key={i}>{sep}
          <div className="max-w-[88%] whitespace-pre-wrap rounded-lg bg-muted px-3 py-2 text-[13px]">{m.text}</div>
          {m.reply && <div className={cn('ml-auto max-w-[88%] whitespace-pre-wrap rounded-lg bg-accent px-3 py-2 text-[13px]', same && 'border border-dashed border-warning')}>
            {m.reply}<small className="mt-1 block text-[11px] text-muted-foreground">{hhmm(m.ts)}{m.checkouts ? `, 결제서 ${m.checkouts}장` : ''}{same ? ', 바로 앞과 같은 답' : ''}</small></div>}
        </React.Fragment> })}</div> : <Note>기록 없음</Note>}
    </Section>
  </>;
}
