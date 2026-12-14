'use client';
// 에이전트: 실행 현황 (status strip; 12 five-minute stacked bars linked to the event list, Datadog metric → logs;
// system, tokens and limits on the right), 점검 결과, 변경 기록, 전체 활동 (Langfuse: list stays, detail on the side).
import React, {useState} from 'react';
import {Bar, BarChart, CartesianGrid, Cell, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis} from 'recharts';
import {useDesk, useRoute} from '@/lib/store';
import {act, ACT, CAT, cn, hhmm, md, num, PCT, pname, rel, won} from '@/lib/util';
import {Badge, Button, Card, Chip, Count, DataTable, ErrorLine, Fold, KV, Meter, N, Note, Raw, Row, Search, Section, Seg, Skeleton, Sub, Tabs, Td, Toolbar} from '@/components/ui';
import {AX, FilterPill, GRID, Tip} from '@/components/chart';
import {PageHead, Stale, WithDetail, refocus} from '@/components/shell';

const STATE: Record<string, [string, any]> = {ok: ['정상', 'ok'], warn: ['주의', 'warn'], fail: ['문제', 'fail']};
const stateTag = (s: string) => { const [l, t] = STATE[s] || [s, 'neutral']; return <Badge tone={t}>{l}</Badge> };
const CATS = ['sl', 'mk', 'mo', 'ow', 'bd', 'th', 'zz'];
const catColor = (k: string) => `var(--cat-${k})`;

export default function Agent() {
  const {st, go} = useRoute();
  const H = useDesk('harness'), S = useDesk('dash'), T = useDesk('tools'), A = useDesk(st.tab === 'activity' ? 'activity' : null, 15000);
  const h = H.data, d = S.data || {};
  const close = () => { const s = st.sel; go({sel: ''}, true); refocus(s) };
  const ctx = {h, d, tools: T.data, a: A.data};
  const det = h && st.sel ? detail(st.sel, ctx) : null;
  return <WithDetail detail={det && det.body} title={det && det.title} onClose={close}>
    <div className="grid gap-5">
      <PageHead title="에이전트" asOf={h?.ts ? `데이터 ${hhmm(h.ts)} 기준` : ''} onRefresh={() => { H.reload(); S.reload(); T.reload(); A.reload() }} busy={H.loading}
        tabs={<Tabs value={st.tab} options={[['run', '실행 현황'], ['checks', '점검 결과'], ['changes', '변경 기록'], ['activity', '전체 활동']]}
          onChange={tab => go({tab, sel: '', f: 'all', q: '', w: '', c: '', t: 'all'}, true)} />} />
      <Stale entries={[H, S]} onRetry={H.reload} />
      {!h ? (H.error ? <ErrorLine error={H.error} onRetry={H.reload} /> : <Skeleton rows={8} />)
        : st.tab === 'checks' ? <Checks ctx={ctx} /> : st.tab === 'changes' ? <Changes h={h} /> : st.tab === 'activity' ? (A.data ? <Activity a={A.data} /> : A.error ? <ErrorLine error={A.error} onRetry={A.reload} /> : <Skeleton rows={8} />)
        : <Run h={h} d={d} />}
    </div>
  </WithDetail>;
}

// ---- 실행 현황 ------------------------------------------------------------------------------------------------------------
function Run({h, d}: {h: any; d: any}) {
  const {st, go} = useRoute();
  const loop = h.health.find((r: any) => r.key === 'loop') || {}, last = h.steps[0], probs = d.checks?.problems || [];
  const wake = loop.wake || d.wake;
  // 12 bins of 5 minutes, oldest first; each bin counts actions per category
  const bins = Array.from({length: 12}, (_, i) => ({i, end: h.ts - (11 - i) * 300, ...Object.fromEntries(CATS.map(k => [k, 0]))} as any));
  for (const [ts, a] of h.pulse || []) { const i = 11 - Math.floor((h.ts - ts) / 300); if (i >= 0 && i < 12) bins[i][act(a)[1]]++ }
  const used = CATS.filter(k => bins.some(b => b[k])), total = bins.reduce((s, b) => s + CATS.reduce((x, k) => x + b[k], 0), 0);
  const w = st.w === '' ? -1 : +st.w, c = st.c;
  const binLabel = (b: any) => `${hhmm(b.end - 300)}–${hhmm(b.end)}`;
  const steps = h.steps.filter((x: any) => (w < 0 || (x.ts > bins[w].end - 300 && x.ts <= bins[w].end)) && (!c || act(x.action)[1] === c));
  const groups: any[][] = [];
  for (const x of steps) { const l = groups.at(-1); if (l && l[0].action === x.action) l.push(x); else groups.push([x]) }
  const t = d.tokens || {}, agl = d.agent_limits, lim = d.limits || {};
  const top = h.tools.slice().sort((a: any, b: any) => (b.last || 0) - (a.last || 0)).slice(0, 6);
  return <>
    <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
      <div className="rounded-lg border bg-card px-5 py-4"><div className="text-[13px] font-medium text-muted-foreground">현재 상태</div>
        <div className="mt-1 flex items-center gap-2 text-xl font-semibold">{loop.value || '-'} {stateTag(loop.state)}</div><div className="mt-1 text-xs text-muted-foreground clamp2">{loop.detail}</div></div>
      <div className="rounded-lg border bg-card px-5 py-4"><div className="text-[13px] font-medium text-muted-foreground">다음 실행</div>
        <div className="mt-1 text-xl font-semibold tnum">{wake ? hhmm(wake) : '예정 없음'}</div><div className="mt-1 text-xs text-muted-foreground">{wake ? '에이전트가 정한 깨어날 시각' : '대기 이유가 기록되지 않았습니다'}</div></div>
      <button type="button" onClick={() => go({tab: 'checks', sel: '', f: 'all', q: '', w: '', c: ''}, true)} className="rounded-lg border bg-card px-5 py-4 text-left hover:bg-muted/60 cursor-pointer">
        <div className="text-[13px] font-medium text-muted-foreground">점검할 문제</div>
        <div className={cn('mt-1 text-xl font-semibold tnum', probs.length && 'text-warning')}>{probs.length}건</div>
        <div className="mt-1 text-xs text-muted-foreground">{probs.length ? '점검 결과 보기 →' : '자동 점검에서 찾은 문제 없음'}</div></button>
      <div className="rounded-lg border bg-card px-5 py-4"><div className="text-[13px] font-medium text-muted-foreground">마지막 실행</div>
        <div className="mt-1 truncate text-xl font-semibold">{last ? act(last.action)[0] : '-'}</div><div className="mt-1 text-xs text-muted-foreground clamp2">{last ? `${rel(last.ts)}: ${last.thought}` : '기록 없음'}</div></div>
    </div>
    <div className="grid gap-4 xl:grid-cols-12">
      <div className="grid content-start gap-4 xl:col-span-8">
        <Card title="최근 60분 활동" desc="5분 단위"
          action={<span className="text-xs text-muted-foreground tnum">{hhmm(h.ts)} 기준 {total}개</span>}>
          {total ? <div className="grid gap-3">
            <div className="h-[200px]"><ResponsiveContainer>
              <BarChart data={bins} margin={{top: 4, right: 4, left: 4, bottom: 0}} onClick={(e: any) => e && e.activeTooltipIndex != null && go({w: String(e.activeTooltipIndex) === st.w ? '' : String(e.activeTooltipIndex)})}>
                <CartesianGrid {...GRID} />
                <XAxis dataKey="i" {...AX} tickFormatter={i => (i % 3 === 2 || i === 11 ? hhmm(bins[i].end) : '')} interval={0} />
                <YAxis {...AX} width={28} allowDecimals={false} />
                <Tooltip cursor={{fill: 'var(--muted)'}} content={<Tip title={(_, b) => binLabel(b)} rows={b => used.filter(k => b[k]).map(k => [CAT[k], b[k] + '개', catColor(k)] as [string, string, string])} />} />
                {used.map((k, j) => <Bar key={k} dataKey={k} stackId="a" fill={catColor(k)} radius={j === used.length - 1 ? [3, 3, 0, 0] : 0} maxBarSize={40} className="cursor-pointer">
                  {bins.map(b => <Cell key={b.i} fillOpacity={(w >= 0 && b.i !== w) || (c && c !== k) ? 0.25 : 1} />)}
                </Bar>)}
              </BarChart>
            </ResponsiveContainer></div>
            <div className="flex flex-wrap gap-1.5">{used.map(k => <Chip key={k} on={c === k} onClick={() => go({c: c === k ? '' : k})}>
              <span className="h-2 w-2 rounded-[2px]" style={{background: catColor(k)}} />{CAT[k]} {bins.reduce((s, b) => s + b[k], 0)}</Chip>)}</div>
          </div> : <Note>활동 없음{wake ? `, ${hhmm(wake)} 재개` : ''}</Note>}
        </Card>
        <Card title="행동 목록" desc="연속 행동은 묶음"
          action={(w >= 0 || c) ? <div className="flex gap-1.5">{w >= 0 && <FilterPill label={binLabel(bins[w])} onClear={() => go({w: ''})} />}{c && <FilterPill label={CAT[c]} onClear={() => go({c: ''})} />}</div> : undefined}>
          {groups.length ? <ul className="divide-y">{groups.slice(0, 30).map((g, i) => { const x = g[0], [lb, k] = act(x.action);
            return <li key={i} className="flex gap-3 py-2.5 text-sm">
              <time className="w-11 shrink-0 text-xs text-muted-foreground tnum pt-0.5">{hhmm(x.ts)}</time>
              <span className="mt-1.5 h-2 w-2 shrink-0 rounded-[2px]" style={{background: catColor(k)}} />
              <span className="min-w-0"><b className="font-medium">{lb}{g.length > 1 && ` ×${g.length}`}</b> <span className="font-mono text-xs text-muted-foreground">{x.action}</span>
                <span className="mt-0.5 block text-[13px] text-muted-foreground">{x.thought}{x.why ? ', 이유: ' + x.why : ''}</span></span>
            </li> })}</ul> : <Note>{w >= 0 || c ? '조건에 맞는 행동 없음' : '기록 없음'}</Note>}
        </Card>
        <AgentRoi />
      </div>
      <div className="grid content-start gap-4 xl:col-span-4">
        <Card title="시스템 상태"><ul className="divide-y">{h.health.filter((r: any) => r.key !== 'loop').map((r: any) =>
          <li key={r.key || r.name} className="flex gap-3 py-2.5 text-sm"><span className="min-w-0 flex-1"><span className="font-medium">{r.name}</span> {stateTag(r.state)}<Sub>{r.detail}</Sub></span><span className="tnum whitespace-nowrap">{r.value}</span></li>)}</ul></Card>
        <Card title="모델 토큰" desc="오늘">
          <div className="grid gap-2"><div className="flex justify-between text-sm tnum"><span>사용 <b className="font-semibold">{num(t.today)}</b></span><span className="text-muted-foreground">상한 {num(t.cap)}</span></div>
            <Meter value={t.today || 0} max={t.cap || 0} hot={t.cap && t.today / t.cap >= 0.8} />
            <KV rows={[['남음', num(Math.max(0, (t.cap || 0) - (t.today || 0)))], ['정산 1건당', t.per_settle ? `${num(t.per_settle)} (정산 ${num(t.settles_today)}건)` : '오늘 정산 없음']]} /></div>
        </Card>
        <Card title="운영 한도" desc="에이전트 설정 / 주인 상한">
          {agl ? <div className="grid gap-3">{PCT.map(([k, lb]) => { const v = agl[k] || 0, cap = +lim[k] || 0;
            return <div key={k} className="grid gap-1.5"><div className="flex justify-between text-sm"><span>{lb}</span><span className="tnum">{num(v)} / {num(cap)}</span></div><Meter value={v} max={cap} /></div> })}
            <Fold label="한도 계산 근거"><Raw>{agl.reason || '이유 없음'}</Raw><Note>{agl.set_at || ''} 설정{(agl.over_ceiling || []).length ? ', 상한 초과분은 잘림' : ''}. 주인 상한은 대화 화면의 '나'에서 바꿉니다.</Note></Fold>
          </div> : <Note>미설정</Note>}
        </Card>
        <Card title="도구 사용" desc="최근 실행순" action={<a href="#tools" className="text-[13px] font-medium text-primary hover:underline">전체 도구</a>}>
          <ul className="divide-y">{top.map((x: any) => <li key={x.name} className="flex gap-2 py-2 text-sm">
            <span className="mt-1.5 h-2 w-2 shrink-0 rounded-[2px]" style={{background: catColor(act(x.name)[1])}} />
            <span className="min-w-0 flex-1 truncate">{act(x.name)[0]}</span>
            <span className="tnum whitespace-nowrap text-muted-foreground">{num(x.uses)}회{x.fails ? <span className="text-destructive">, 실패 {num(x.fails)}</span> : ''}, {rel(x.last)}</span></li>)}</ul>
        </Card>
      </div>
    </div>
  </>;
}

function AgentRoi() {
  const A = useDesk('analytics?days=7');
  const roi = A.data?.agent_roi;
  if (!roi || !(roi.daily || []).length) return null;
  return <Card title="에이전트 ROI (일별 토큰 대비 정산 · 이익)" desc={`7일 총 ${(roi.tokens_total / 1e6).toFixed(1)}M 토큰 · 호출 ${num(roi.calls_total)}회 (오류 ${num(roi.error_calls)}회)`}>
    <div className="mb-3 grid grid-cols-3 gap-2 text-sm">
      <div className="rounded-xl bg-muted/60 px-3 py-2"><div className="text-xs text-muted-foreground">정산 1건당 토큰</div><div className="mt-0.5 font-semibold tnum">{roi.tokens_per_settle ? (roi.tokens_per_settle / 1e6).toFixed(2) + 'M' : '-'}</div></div>
      <div className="rounded-xl bg-muted/60 px-3 py-2"><div className="text-xs text-muted-foreground">1M 토큰당 영업이익</div><div className={cn('mt-0.5 font-semibold tnum', (roi.profit_per_m_tokens || 0) < 0 ? 'text-destructive' : 'text-success')}>{roi.profit_per_m_tokens != null ? won(roi.profit_per_m_tokens) : '-'}</div></div>
      <div className="rounded-xl bg-muted/60 px-3 py-2"><div className="text-xs text-muted-foreground">LLM 호출 성공률</div><div className="mt-0.5 font-semibold tnum">{roi.calls_total ? (100 * (roi.calls_total - roi.error_calls) / roi.calls_total).toFixed(1) + '%' : '-'}</div></div>
    </div>
    <div className="h-[190px]"><ResponsiveContainer>
      <ComposedChart data={roi.daily} margin={{top: 6, right: 8, left: 0, bottom: 0}}>
        <CartesianGrid {...GRID} />
        <XAxis dataKey="day" {...AX} tickFormatter={(s: string) => s.slice(5)} />
        <YAxis yAxisId="l" {...AX} width={34} tickFormatter={v => v + 'M'} />
        <YAxis yAxisId="r" orientation="right" {...AX} width={32} allowDecimals={false} />
        <Tooltip cursor={{fill: 'var(--muted)'}} content={<Tip title={l => String(l)} rows={p => [
          ['토큰', `${p.tokens_m}M`, 'var(--chart-other)'],
          ['정산', `${num(p.settlements)}건`, 'var(--chart-us)'],
          ['영업이익', won(p.operating)],
        ]} />} />
        <Bar yAxisId="l" dataKey="tokens_m" fill="var(--chart-other)" fillOpacity={0.35} radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} />
        <Line yAxisId="r" type="monotone" dataKey="settlements" stroke="var(--chart-us)" strokeWidth={2.2} dot={{r: 3}} isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer></div>
  </Card>;
}

// ---- 점검 결과 ------------------------------------------------------------------------------------------------------------
const lastTest = (t: any) => (t.versions || []).reduce((a: any, v: any) => (!a || v.ts > a.ts ? v : a), null);
// a harness problem line: "[S2 a2a_handler] A-12 title (+8: B-10, ...) :: A-12 title: rule. 예: ... // B-10 ..."
function problems(d: any, tools: any) {
  const ck = d.checks || {}, out: any[] = [];
  (ck.problems || []).forEach((p: string, i: number) => {
    const m = /^\[(S\d+)\s+([\w_]+)\]\s*(.*?)\s*::\s*([\s\S]*)$/.exec(p);
    const head = m ? m[3].replace(/\s*\(\+\d+:[^)]*\)\s*$/, '') : p.split(/[:\[(]/)[0].slice(0, 90);
    const tool = m ? m[2] : (Object.keys(ACT).find(k => p.includes(k)) || '');
    const parts = (m ? m[4] : p).split(/\s+\/\/\s+/).map(x => { const [rule, ex] = x.split(/\s예:\s/); const t = rule.match(/^([A-Z]-\d+\s[^:]+):\s?/) || [];
      return {title: t[1] || '', rule: t[1] ? rule.slice(t[0].length) : rule, ex: ex ? ex.split(/\s\|\s/) : []} });
    out.push({id: 'p' + i, kind: /재생 실패|REPLAY/i.test(head) ? 'test' : 'ops', head, tool, n: parts.filter(x => x.title).length || 1, parts, raw: p, at: ck.at});
  });
  for (const t of tools?.tools || []) {                                                       // the newest version of a tool failed its test
    const v = lastTest(t);
    if (v && !v.passed) out.push({id: 'tv:' + t.name, kind: 'test', head: `${t.name} v${v.version} 테스트 실패`, tool: t.name, n: 1, parts: [{title: '', rule: v.error || '오류 메시지 없음', ex: []}], raw: v.error || '', at: md(v.ts)});
  }
  return out;
}
function Checks({ctx}: {ctx: any}) {
  const {st, go} = useRoute();
  const ck = ctx.d.checks || {}, rp = ck.replies || {}, all = problems(ctx.d, ctx.tools), q = st.q.trim().toLowerCase();
  const rows = all.filter(x => st.f === 'all' || x.kind === st.f).filter(x => !q || (x.raw + x.tool).toLowerCase().includes(q));
  const stat = ([['dup_checkout_24h', '같은 상품 결제서 중복'], ['reprice_up_24h', '결제서 가격을 올려 다시 발급'], ['no_alt_24h', '재고 없음만 답하고 대안 없음'], ['checkout_for_gone_unit', '팔린 단위로 결제서 발급']] as [string, string][]).filter(([k]) => rp[k] != null);
  const reset = () => go({f: 'all', q: ''});
  return <>
    <Card title="점검 결과" desc={`자동 점검 ${ck.at || '-'}`} bodyClass="grid gap-3">
      <Toolbar count={<Count shown={rows.length} total={all.length} unit="건" filtered={st.f !== 'all' || !!q} onReset={reset} />}>
        <Search value={st.q} onChange={q => go({q})} placeholder="점검 결과 검색" />
        {([['all', '전체'], ['ops', '실제 운영'], ['test', '테스트']] as [string, string][]).map(([k, l]) =>
          <Chip key={k} on={st.f === k} onClick={() => go({f: k})}>{l} <span className="tnum opacity-70">{k === 'all' ? all.length : all.filter(x => x.kind === k).length}</span></Chip>)}
      </Toolbar>
      <DataTable head={[['요약'], ['관련 도구'], ['구분'], ['최근 확인', 'hidden md:table-cell'], ['상태']]}
        empty={all.length ? <>조건에 맞는 결과가 없습니다. <Button variant="link" onClick={reset}>필터 초기화</Button></> : '자동 점검에서 찾은 문제가 없습니다.'}>
        {rows.map(x => <Row key={x.id} id={x.id} sel={st.sel} onOpen={id => go({sel: st.sel === id ? '' : id}, true)}>
          <Td className="min-w-[260px]"><span className="font-medium">{x.head}</span>{x.n > 1 && <Sub>문제 {x.n}개 묶음</Sub>}</Td>
          <Td className="whitespace-nowrap">{x.tool ? <>{act(x.tool)[0]}<Sub mono>{x.tool}</Sub></> : '-'}</Td>
          <Td>{x.kind === 'test' ? <Badge tone="outline">테스트</Badge> : <Badge tone="primary">실제 운영</Badge>}</Td>
          <Td className="hidden whitespace-nowrap tnum text-muted-foreground md:table-cell">{x.at || '-'}</Td>
          <Td><Badge tone="warn">확인 필요</Badge></Td>
        </Row>)}
      </DataTable>
    </Card>
    {(stat.length > 0 || rp.inquiries != null) && <Card title="응대 지표" desc={ck.at || ''}>
      <ul className="divide-y text-sm">
        {rp.inquiries != null && <li className="flex justify-between py-2"><span>최근 2시간 문의 중 결제서 없는 답</span><span className="tnum">{num(rp.no_checkout)} / {num(rp.inquiries)}건</span></li>}
        {stat.map(([k, l]) => <li key={k} className="flex justify-between py-2"><span>{l}</span><span className="tnum">{num(rp[k])}건{/_24h$/.test(k) ? ' (24시간)' : ''}</span></li>)}
      </ul>
    </Card>}
  </>;
}

// ---- 변경 기록 ------------------------------------------------------------------------------------------------------------
const KINDS: Record<string, string> = {all: '전체', tool: '도구', memory: '메모리', skill: '스킬', goal: '지시'};
function changeGroups(h: any) {
  const g = new Map<string, any>();
  for (const c of h.changes || []) {
    const key = c.kind + ':' + String(c.title || '').replace(/\s+v\d+$/, '');
    if (!g.has(key)) g.set(key, {id: key, kind: c.kind, target: key.slice(c.kind.length + 1), items: []});
    g.get(key).items.push(c);
  }
  return [...g.values()];
}
function Changes({h}: {h: any}) {
  const {st, go} = useRoute();
  const all = changeGroups(h), rows = all.filter(x => st.f === 'all' || x.kind === st.f), have = new Set(all.map(x => x.kind));
  return <Card title="변경 기록" desc="대상별 변경 내역" bodyClass="grid gap-3">
    <Toolbar count={<Count shown={rows.length} total={all.length} unit="개 대상" filtered={st.f !== 'all'} onReset={() => go({f: 'all'})} />}>
      {Object.entries(KINDS).filter(([k]) => k === 'all' || have.has(k)).map(([k, l]) => <Chip key={k} on={st.f === k} onClick={() => go({f: k})}>{l}</Chip>)}
    </Toolbar>
    <DataTable head={[['대상'], ['종류'], ['변경', 'text-right'], ['최근 변경'], ['최근 내용', 'hidden md:table-cell']]} empty="아직 없습니다. 메모리와 스킬은 현황 서버가 켜진 뒤의 변경부터 쌓입니다.">
      {rows.map(x => { const c = x.items[0], n = (c.added || []).length + (c.removed || []).length, v = String(c.title).match(/v\d+$/);
        return <Row key={x.id} id={'chg:' + x.id} sel={st.sel} onOpen={id => go({sel: st.sel === id ? '' : id}, true)}>
          <Td><span className="font-medium">{x.target}</span>{v && <Sub>현재 {v[0]}</Sub>}</Td>
          <Td>{KINDS[x.kind] || x.kind}</Td><Td className={N}>{x.items.length}번</Td>
          <Td className="whitespace-nowrap">{rel(c.ts)}<Sub>{md(c.ts)}</Sub></Td>
          <Td className="hidden max-w-[360px] md:table-cell"><span className="clamp1">{(c.added || [])[0] || ''}</span><Sub>{n}줄 바뀜</Sub></Td>
        </Row> })}
    </DataTable>
  </Card>;
}

// ---- 전체 활동 ------------------------------------------------------------------------------------------------------------
const EV: Record<string, string> = {customer: '손님 문의', say: '먼저 알림', card: '에이전트 보고', review: '시장 리뷰', tool: '도구 변경', exp: '실험', owner: '주인'};
const evKind = (e: any) => (e.kind === 'card' && /^REVIEW\b/.test(e.title) ? 'review' : e.kind);
const TSPAN: [string, string, number][] = [['1h', '1시간', 3600], ['6h', '6시간', 21600], ['24h', '24시간', 86400], ['all', '전체', Infinity]];
function actGroups(evs: any[]) {
  const g: any[] = [];
  for (const e of evs) {
    const l = g.at(-1), k = evKind(e), key = k === 'customer' ? e.title : k === 'tool' ? (e.title.match(/: (\S+) v/) || [])[1] : null;
    if (l && key && l.key === key && l.kind === k && l.items.at(-1).ts - e.ts < 1800) l.items.push(e);
    else g.push({id: 'ev:' + e.ts + ':' + e.kind, key, kind: k, items: [e]});
  }
  return g;
}
let shownUpTo = 0;                                                                         // new events wait behind a button
function Activity({a}: {a: any}) {
  const {st, go} = useRoute();
  const [upTo, setUpTo] = useState(() => shownUpTo || (shownUpTo = a.events[0]?.ts || 0));
  const now = Date.now() / 1000, span = (TSPAN.find(x => x[0] === st.t) || TSPAN[3])[2], q = st.q.trim().toLowerCase();
  const evs = a.events.filter((e: any) => !upTo || e.ts <= upTo), fresh = a.events.length - evs.length, have = new Set(evs.map(evKind));
  const rows = evs.filter((e: any) => (st.f === 'all' || evKind(e) === st.f) && now - e.ts <= span && (!q || (e.title + ' ' + e.text + ' ' + (e.more || '')).toLowerCase().includes(q)));
  const groups = actGroups(rows);
  const reset = () => go({f: 'all', q: '', t: 'all'});
  return <Card title="전체 활동" desc="최근 이틀" bodyClass="grid gap-3"
    action={fresh > 0 ? <Button variant="primary" size="sm" onClick={() => { shownUpTo = a.events[0].ts; setUpTo(shownUpTo) }}>새 활동 {fresh}건 보기</Button> : undefined}>
    <Toolbar count={<Count shown={rows.length} total={evs.length} unit="건" filtered={st.f !== 'all' || !!q || st.t !== 'all'} onReset={reset} />}>
      <Search value={st.q} onChange={q => go({q})} placeholder="활동 검색" />
      <Seg label="시간 범위" value={st.t} options={TSPAN.map(x => [x[0], x[1]])} onChange={t => go({t})} />
    </Toolbar>
    <div className="flex flex-wrap gap-1.5">{[['all', '전체'] as [string, string], ...Object.entries(EV).filter(([k]) => have.has(k))].map(([k, l]) =>
      <Chip key={k} on={st.f === k} onClick={() => go({f: k})}>{l}</Chip>)}</div>
    <DataTable head={[['시각'], ['유형'], ['대상'], ['결과', 'hidden md:table-cell']]} empty={<>조건에 맞는 활동이 없습니다. <Button variant="link" onClick={reset}>필터 초기화</Button></>}>
      {groups.slice(0, 120).map(g => { const e = g.items[0], k = g.kind, n = g.items.length;
        let who = e.title, res = String(e.text || '').split('\n')[0];
        if (k === 'customer') who = pname(e.title.replace(/의 문의$/, ''));
        else if (k === 'review') { const [first, ...rest] = String(e.text).split(/(?<=[.\n])/); who = first.trim().slice(0, 60) || '시장 리뷰'; res = rest.join('').trim().split('\n')[0] }
        else if (k === 'tool') who = e.title.replace(/^도구 (제작|개선): /, '');
        else if (k === 'say') who = '주인에게';
        return <Row key={g.id} id={g.id} sel={st.sel} onOpen={id => go({sel: st.sel === id ? '' : id}, true)}>
          <Td className="whitespace-nowrap tnum">{hhmm(e.ts)}<Sub>{new Date(e.ts * 1000).toLocaleDateString('ko-KR', {month: 'numeric', day: 'numeric'})}</Sub></Td>
          <Td className="whitespace-nowrap">{EV[k] || k}{n > 1 && <span className="text-muted-foreground"> {n}건</span>}</Td>
          <Td className="min-w-[180px] font-medium">{who}</Td>
          <Td className="hidden max-w-[420px] md:table-cell"><div className="flex items-start gap-1.5">{k === 'tool' && (/실패/.test(e.text) ? <Badge tone="fail">실패</Badge> : <Badge>통과</Badge>)}<span className="clamp2 text-muted-foreground">{res}</span></div></Td>
        </Row> })}
    </DataTable>
  </Card>;
}

function detail(id: string, ctx: any): {title: string; body: React.ReactNode} | null {
  if (/^(p\d|tv:)/.test(id)) {
    const x = problems(ctx.d, ctx.tools).find(p => p.id === id);
    if (!x) return null;
    return {title: x.head, body: <>
      <KV rows={[['관련 도구', x.tool || '-'], ['구분', x.kind === 'test' ? '테스트' : '실제 운영'], ['최근 확인', x.at || '-']]} />
      {x.parts.map((p: any, i: number) => <Section key={i} title={p.title ? `${p.title}${/재생 실패/.test(p.title) ? ' (테스트 재생)' : ''}` : undefined}>
        <KV rows={[[x.id.startsWith('tv:') ? '실제 결과' : '점검 내용', p.rule]]} />
        {p.ex.length > 0 && <><p className="text-xs text-muted-foreground">관련 대화와 실행</p><ul className="divide-y text-sm">{p.ex.map((e: string, j: number) => <li key={j} className="py-1.5">{e}</li>)}</ul></>}
      </Section>)}
      {/REPLAY|scenario|test\.py/.test(x.raw) && <Section title="재현 조건"><p className="text-sm">도구를 다시 만들 때 하네스가 저장된 손님 문장(REPLAY)을 새 코드로 다시 돌립니다.</p></Section>}
      <Fold label="원문 로그"><Raw>{x.raw}</Raw></Fold>
    </>};
  }
  if (id.startsWith('chg:')) {
    const g = changeGroups(ctx.h).find(x => 'chg:' + x.id === id);
    if (!g) return null;
    return {title: g.target, body: <>
      <KV rows={[['종류', KINDS[g.kind] || g.kind], ['변경', `${g.items.length}번`]]} />
      <Section title="개별 기록">{g.items.map((c: any, i: number) => <div key={i} className="grid gap-1.5 border-b pb-3 last:border-0">
        <div className="flex gap-2 text-sm"><b className="font-medium">{c.title}</b><time className="ml-auto text-xs text-muted-foreground tnum">{md(c.ts)}</time></div>
        <ul className="grid gap-0.5 font-mono text-xs">{(c.added || []).map((l: string, j: number) => <li key={'a' + j} className="rounded-sm bg-success-soft px-2 py-0.5 text-success [overflow-wrap:anywhere]">+ {l}</li>)}
          {(c.removed || []).map((l: string, j: number) => <li key={'r' + j} className="rounded-sm bg-destructive-soft px-2 py-0.5 text-destructive line-through [overflow-wrap:anywhere]">− {l}</li>)}</ul>
      </div>)}</Section>
    </>};
  }
  if (id.startsWith('ev:') && ctx.a) {
    const [, ts, kind] = id.split(':'), e0 = ctx.a.events.findIndex((e: any) => String(e.ts) === ts && e.kind === kind);
    if (e0 < 0) return null;
    const g = actGroups(ctx.a.events.slice(e0))[0];
    const w = g.kind === 'customer' ? g.items[0].title.replace(/의 문의$/, '') : '';
    return {title: `${EV[g.kind] || g.kind}${g.items.length > 1 ? ` ${g.items.length}건` : ''}`, body: <>
      {w && <a href={'#customers?sel=' + encodeURIComponent(w)} className="inline-flex h-9 w-max items-center rounded-md border px-3.5 text-sm font-medium hover:bg-muted">고객 화면에서 {pname(w)} 보기</a>}
      {g.items.map((e: any, i: number) => <Section key={i} title={`${md(e.ts)} ${e.title}`}><p className="whitespace-pre-wrap text-sm">{e.text}</p>{e.more && <Fold label="원문 보기"><Raw>{e.more}</Raw></Fold>}</Section>)}
    </>};
  }
  return null;
}
