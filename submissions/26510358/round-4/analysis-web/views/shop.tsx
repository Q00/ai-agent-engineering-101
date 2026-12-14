'use client';
// 가게 운영: 상품·재고 (restock comparison table + review request), 판매·순위 (rank step chart 8 cols, our last-60-minute
// counts 4 cols, competitor table with our row pinned; Vercel Analytics layout), 실험 (table marked 인과 미확인).
import React, {useState} from 'react';
import {Area, AreaChart, Bar, CartesianGrid, ComposedChart, Line, ReferenceDot, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis} from 'recharts';
import {useDesk, useLocal, useRoute} from '@/lib/store';
import {cn, deskCall, md, num, pct, short} from '@/lib/util';
import {Badge, Button, Card, Chip, Count, DataTable, ErrorLine, Fold, KV, N, Note, Raw, Row, Search, Section, Seg, Select, Skeleton, Sub, Tabs, Td, Toolbar} from '@/components/ui';
import {AX, FilterPill, GRID, Tip} from '@/components/chart';
import {PageHead, Stale, WithDetail, refocus} from '@/components/shell';

const VARS: Record<string, string> = {max_loss_per_day: '하루 처분 손실 한도', max_pay_per_day: '하루 매입 한도', max_pay_per_call: '회당 매입 한도', daily_tokens: '하루 토큰 상한',
  ask_demand: '손님 요청 수', target_held: '목표 보유', held_now: '현재 보유', '24h': '24시간'};
const humanVars = (t: string) => String(t).replace(/max_loss_per_day|max_pay_per_day|max_pay_per_call|daily_tokens|ask_demand|target_held|held_now|\b24h\b/g, k => VARS[k]);
type RQ = Record<string, {st: 'sent' | 'fail'; at: number; check: string; reply?: string; err?: string}>;

function recs(d: any, RQ: RQ) {
  return ((d?.checks?.restock) || []).map((r: any) => {
    const id = r.sku || r.item, held = r.held_now, target = r.target_held;
    const ev: [string, string] = r.missed_buyers_24h ? [`찾은 손님 ${num(r.missed_buyers_24h)}명`, '24시간 품절 중 실측'] : r.asks_24h != null ? [`손님 요청 ${num(r.asks_24h)}건`, '실측, 24시간']
      : r.market_settles_24h != null ? [`시장 판매 ${num(r.market_settles_24h)}건`, '시장 전체, 24시간'] : ['근거 수치 없음', ''];
    const fc = String(r.demand || '').match(/([\d.]+)h 동안 예상 수요 ([\d.]+)개/) || [];
    const gap = held != null && target != null ? Math.max(0, target - held) : null, per = (String(r.verdict || '').match(/한 번에 ([\d~]+)개/) || [])[1];
    const qty: [string, string] = gap != null ? [`${num(gap)}개`, '목표 − 현재'] : per ? [`${per}개씩`, '에이전트 판단 문구'] : ['-', ''];
    const noSample = r.median_b == null, low = held != null && target != null && held < target;
    const buy = /매입|buy|채울|목표 보유/.test(r.verdict || '');
    const rq = RQ[id] && Date.now() / 1000 - RQ[id].at < 6 * 3600 ? RQ[id] : null;        // a request shows for 6 hours
    return {id, r, held, target, ev, fc, qty, noSample, low, buy, rq, name: r.name || r.item};
  });
}
type Rec = ReturnType<typeof recs>[number];

export default function Shop() {
  const {st, go} = useRoute();
  const S = useDesk('dash'), d = S.data;
  const [RQ, setRQ] = useLocal<RQ>('analysis-rq', {});
  const close = () => { const s = st.sel; go({sel: ''}, true); refocus(s) };
  const all = d ? recs(d, RQ) : [];
  const det = d && st.sel ? (st.sel.startsWith('exp:') ? expDetail(d, st.sel.slice(4), S.reload) : restockDetail(d, all.find((x: Rec) => x.id === st.sel), RQ, setRQ)) : null;
  return <WithDetail detail={det && det.body} title={det && det.title} onClose={close}>
    <div className="grid gap-5">
      <PageHead title="가게 운영" desc={d?.checks?.at ? `자동 점검 ${d.checks.at}` : undefined} onRefresh={S.reload} busy={S.loading}
        asOf={d?.ts ? `데이터 ${md(d.ts)} 기준` : ''}
        tabs={<Tabs value={st.tab} options={[['stock', '상품 재고'], ['sales', '판매 순위'], ['exp', '실험']]} onChange={tab => go({tab, sel: '', f: 'all', q: ''}, true)} />} />
      <Stale entries={[S]} onRetry={S.reload} />
      {!d ? (S.error ? <ErrorLine error={S.error} onRetry={S.reload} /> : <Skeleton rows={8} />)
        : st.tab === 'sales' ? <Sales d={d} /> : st.tab === 'exp' ? <Exp d={d} /> : <Stock d={d} all={all} />}
    </div>
  </WithDetail>;
}

// ---- 상품·재고 ---------------------------------------------------------------------------------------------------------
const SHOPF: [string, string, (x: Rec) => any][] = [['all', '전체', () => true], ['low', '재고 부족', x => x.low], ['sample', '시세 표본 부족', x => x.noSample], ['asked', '검토 요청됨', x => x.rq]];
function Stock({d, all}: {d: any; all: Rec[]}) {
  const {st, go} = useRoute(), q = st.q.trim().toLowerCase();
  const pass = (SHOPF.find(f => f[0] === st.f) || SHOPF[0])[2];
  const rows = all.filter(pass).filter(x => !q || (x.name + ' ' + x.id + ' ' + x.r.verdict).toLowerCase().includes(q));
  const reset = () => go({f: 'all', q: ''});
  const w: any[] = d.wanted?.items || [], wmx = Math.max(1, ...w.map(x => +x.n || 0));
  return <>
    <Card title="매입 검토 후보" desc={undefined} bodyClass="grid gap-3">
      <Toolbar count={<Count shown={rows.length} total={all.length} unit="건" filtered={st.f !== 'all' || !!q} onReset={reset} />}>
        <Search value={st.q} onChange={q => go({q})} placeholder="상품 검색" />
        {SHOPF.map(([k, l, f]) => <Chip key={k} on={st.f === k} onClick={() => go({f: k})}>{l}{k !== 'all' && <span className="tnum opacity-70">{all.filter(f).length}</span>}</Chip>)}
      </Toolbar>
      {!all.length ? <Note>추천 없음</Note> :
        <DataTable head={[['상품'], ['수요 근거'], ['현재 → 목표', 'text-right'], ['추천 수량', 'text-right'], ['확인 사항']]}
          empty={<>조건에 맞는 후보가 없습니다. <Button variant="link" onClick={reset}>필터 초기화</Button></>}>
          {rows.map(x => <Row key={x.id} id={x.id} sel={st.sel} onOpen={id => go({sel: st.sel === id ? '' : id}, true)}>
            <Td className="min-w-[220px]"><span className="font-medium">{x.name}</span>{x.r.name && x.r.item && <Sub mono>{x.r.item}</Sub>}</Td>
            <Td className="min-w-[160px]">{x.ev[0]}<Sub>{x.ev[1]}{x.fc.length ? `, 예측 ${x.fc[1]}시간 ${x.fc[2]}개` : ''}</Sub></Td>
            <Td className={cn(N, x.low && 'text-warning font-medium')}>{x.held ?? '-'} → {x.target ?? '-'}</Td>
            <Td className={N}>{x.qty[0]}<Sub>{x.qty[1]}</Sub></Td>
            <Td><div className="flex flex-wrap gap-1">
              {x.buy ? <Badge tone="primary">매입 추천</Badge> : <Badge>보류</Badge>}
              {x.low && <Badge tone="warn">재고 부족</Badge>}
              {x.noSample ? <Badge tone="warn">시세 표본 부족</Badge> : x.r.unit_cost == null && <Badge>원가 미확인</Badge>}
              {x.rq && <Badge tone={x.rq.st === 'fail' ? 'fail' : 'primary'}>{x.rq.st === 'fail' ? '요청 실패' : '검토 요청됨'}</Badge>}
            </div></Td>
          </Row>)}
        </DataTable>}
    </Card>
    <Card title="재고가 없었던 문의" desc="24시간">
      {w.length && w[0].n != null ? <>
        <ul className="grid gap-2">{w.map(x => { const hit = all.find(r => r.name.includes(x.item));
          return <li key={x.item} className="grid grid-cols-[minmax(0,160px)_1fr_56px] items-center gap-3 text-sm">
            {hit ? <button type="button" className="truncate text-left text-primary underline-offset-4 hover:underline cursor-pointer" onClick={() => go({q: x.item, f: 'all'})}>{x.item}</button> : <span className="truncate">{x.item}</span>}
            <span className="h-2 rounded-full bg-muted"><span className="block h-full rounded-full bg-chart-other" style={{width: (100 * x.n / wmx).toFixed(1) + '%', background: 'var(--chart-other)'}} /></span>
            <span className="text-right tnum">{num(x.n)}번</span>
          </li> })}</ul>
      </> : <Note>없음</Note>}
    </Card>
  </>;
}

// ---- 판매·순위 ---------------------------------------------------------------------------------------------------------
function Sales({d}: {d: any}) {
  const {st, go} = useRoute();
  const f = d.funnel, mk = d.market || {}, fo = mk.forum || {}, bm: any[] = d.benchmark?.shops || [];
  const [sort, setSort] = useState<[string, number]>(['rank', 1]);
  const [period, setPeriod] = useState('7');
  const us = bm.find(b => b.shop === 'Hermes Shop'), others = bm.filter(b => b !== us);
  others.sort((a, b) => (sort[0] === 'shop' ? String(a.shop).localeCompare(b.shop) : (+a[sort[0]] || 0) - (+b[sort[0]] || 0)) * sort[1]);
  const th = (k: string, l: string, cls = 'text-right') => [<button key={k} type="button" className="inline-flex items-center gap-1 hover:text-foreground cursor-pointer" aria-label={`${l} 정렬`}
    onClick={() => setSort([k, sort[0] === k ? -sort[1] : k === 'rank' || k === 'shop' ? 1 : -1])}>{l}{sort[0] === k ? (sort[1] > 0 ? ' ↑' : ' ↓') : ''}</button>, cls] as [React.ReactNode, string];
  const ours = (d.stages || []).filter(([k]: any) => k !== 'm');
  return <>
    <div className="grid gap-4 xl:grid-cols-12">
      <Card className="xl:col-span-8" title="시장 순위" desc={mk.at ? `${md(mk.at)} 관측` : undefined}
        action={<Select label="순위 기간" value={period} options={[['1', '최근 24시간'], ['7', '최근 7일'], ['0', '라운드 전체']]} onChange={value => { setPeriod(value); go({w: ''}) }} />}>
        {mk.rank ? <Rank mk={mk} period={period} now={mk.at || d.ts} pin={+st.w || 0} onPin={ts => go({w: ts && String(ts) !== st.w ? String(ts) : ''})} onClear={() => go({w: ''})} />
          : <Note>{mk.error ? `순위를 읽지 못함: ${mk.error}` : '관측값 없음'}</Note>}
      </Card>
      <Card className="xl:col-span-4" title="최근 60분" desc={f ? f.at : ''}>
        {f ? <div className="grid gap-4">
          <div className="grid grid-cols-3 divide-x rounded-lg border">{ours.map(([k, l]: any) =>
            <div key={k} className="px-3 py-3"><div className="text-xs text-muted-foreground">우리 {l}</div><div className="mt-1 text-2xl font-semibold tnum">{num(f[k])}</div></div>)}</div>
          <div className="flex items-baseline justify-between rounded-lg bg-muted px-3 py-2.5 text-sm"><span className="text-muted-foreground">시장 전체 정산</span><b className="font-semibold tnum">{num(f.m)}건</b></div>
          <div className="flex items-baseline justify-between text-sm"><span className="text-muted-foreground">오늘 우리 가게 정산{f.stale && <Badge tone="warn" className="ml-2">갱신 지연</Badge>}</span>
            <b className="font-semibold tnum">{f.today == null ? '집계 대기' : num(f.today) + '건'}</b></div>
          {f.checkout_trace && <div className="grid gap-1.5 border-t pt-3">
            {f.trace_summary && <p className="text-sm">{f.trace_summary}</p>}
            <KV rows={[['결제서 검증 일치', `${num(f.checkout_trace.verified)}장`], ['검증 실패', `${num(f.checkout_trace.invalid)}장`],
              ['조건 불일치', `${num(f.checkout_trace.field_mismatch)}장`], ['미검증', `${num(f.checkout_trace.unchecked)}장`]]} />
          </div>}
          <Note>단계별로 따로 센 건수</Note>
        </div> : <Note>기록 없음</Note>}
      </Card>
    </div>
    {bm.length > 1 && <Card title="경쟁 포지셔닝" desc={`벤치마크 ${d.benchmark.at || ''}`}><Positioning bm={bm} /></Card>}
    <HourlyDemand />
    {bm.length > 0 && <Card title="경쟁 가게 비교" desc="우리 가게는 맨 위 고정" bodyClass="grid gap-3">
      <DataTable head={[th('shop', '가게', 'text-left'), th('rank', '순위'), th('settles', '정산'), [...th('buyers', '구매 손님', 'text-right hidden md:table-cell')] as any, th('repeat_pct', '재구매율'),
        [...th('price_gap_pct', '가격 차이', 'text-right hidden md:table-cell')] as any, [...th('lines', '품목', 'text-right hidden lg:table-cell')] as any, th('units', '재고')]}>
        {[us, ...others].filter(Boolean).map(b => <tr key={b.shop} className={cn('border-b last:border-0', b === us && 'bg-accent/60')}>
          <Td className="font-medium whitespace-nowrap">{b === us ? <span className="text-accent-foreground">{b.shop} <Badge tone="primary">우리</Badge></span> : <span className="text-muted-foreground">{b.shop}</span>}</Td>
          <Td className={N}>{num(b.rank)}</Td><Td className={N}>{num(b.settles)}</Td><Td className={cn(N, 'hidden md:table-cell')}>{num(b.buyers)}</Td>
          <Td className={N}>{b.repeat_pct}%</Td><Td className={cn(N, 'hidden md:table-cell')}>{b.price_gap_pct > 0 ? '+' : ''}{b.price_gap_pct}%</Td>
          <Td className={cn(N, 'hidden lg:table-cell')}>{num(b.lines)}</Td><Td className={N}>{num(b.units)}개</Td>
        </tr>)}
      </DataTable>
    </Card>}
    {((fo.top || []).length > 0 || fo.ours != null) && <Card title="포럼 글" desc="1시간">
      {(() => { const r: [string, number, boolean?][] = [['우리', fo.ours || 0, true], ...(fo.top || []).map((x: any) => [x.shop, x.n] as [string, number])], m = Math.max(1, ...r.map(x => x[1]));
        return <ul className="grid gap-2">{r.map(([k, n, u]) => <li key={k} className="grid grid-cols-[minmax(0,160px)_1fr_56px] items-center gap-3 text-sm">
          <span className={cn('truncate', u ? 'font-medium' : 'text-muted-foreground')}>{k}</span>
          <span className="h-2 rounded-full bg-muted"><span className="block h-full rounded-full" style={{width: (100 * n / m).toFixed(1) + '%', background: u ? 'var(--chart-us)' : 'var(--chart-other)'}} /></span>
          <span className="text-right tnum">{num(n)}건</span></li>)}</ul> })()}
    </Card>}
  </>;
}

function Rank({mk, period, now, pin, onPin, onClear}: {mk: any; period: string; now: number; pin: number; onPin: (ts: number) => void; onClear: () => void}) {
  const h: [number, number][] = mk.history || [];
  const cutoff = period === '0' ? 0 : now - Number(period) * 86400;
  const earlier = h.filter(([ts]) => ts < cutoff).at(-1);
  const visible = h.filter(([ts]) => ts >= cutoff && ts < now);
  if (earlier && visible[0]?.[0] !== cutoff) visible.unshift([cutoff, earlier[1]]);
  const pts = [...visible, [now, mk.rank]].map(([ts, rank]) => ({ts, rank}));
  const prev = [...pts].reverse().find(p => p.rank !== mk.rank), chg = prev ? prev.rank - mk.rank : 0;   // vs the last different rank; + means we climbed
  const rs = pts.map(p => p.rank), best = Math.min(...rs), worst = Math.max(...rs);
  let wsum = 0, wt = 0;                                                               // time-weighted average rank
  for (let i = 0; i < pts.length - 1; i++) { const dt = pts[i + 1].ts - pts[i].ts; wsum += pts[i].rank * dt; wt += dt }
  const avg = wt ? wsum / wt : mk.rank, moves = pts.slice(1).filter((p, i) => p.rank !== pts[i].rank).length;
  const long = now - pts[0].ts > 36 * 3600;
  const lab = (ts: number) => new Date(ts * 1000).toLocaleString('ko-KR', long ? {month: 'numeric', day: 'numeric'} : {hour: '2-digit', minute: '2-digit', hour12: false});
  const pinned = pin ? pts.reduce((a, p) => (p.ts <= pin ? p : a), pts[0]) : null;
  const lo = Math.max(1, best - 2), hi = worst + 2;
  const stat = (l: string, v: React.ReactNode) => <div className="px-4 py-3"><div className="text-xs text-muted-foreground">{l}</div><div className="mt-0.5 text-lg font-semibold tnum">{v}</div></div>;
  return <div className="grid gap-4">
    <div className="flex flex-wrap items-end gap-x-3 gap-y-2">
      <b className="text-[40px] font-semibold leading-none tracking-tight tnum">{(pinned || {rank: mk.rank}).rank}<span className="text-2xl">위</span></b>
      <span className="pb-1 text-sm text-muted-foreground tnum">{mk.of}개 가게 중</span>
      {!pinned && <span className={cn('mb-1 inline-flex h-6 items-center rounded-md px-2 text-[13px] font-semibold tnum', chg > 0 ? 'bg-success-soft text-success' : chg < 0 ? 'bg-destructive-soft text-destructive' : 'bg-muted text-muted-foreground')}>
        {chg > 0 ? '▲' : chg < 0 ? '▼' : ''} {chg ? Math.abs(chg) + '계단' : '변동 없음'}</span>}
      {pinned ? <FilterPill label={md(pinned.ts)} onClear={onClear} /> : chg !== 0 && <span className="pb-1 text-xs text-muted-foreground">직전 변경 대비</span>}
    </div>
    <div className="-mx-1 h-[240px]">
      <ResponsiveContainer>
        <AreaChart data={pts} margin={{top: 12, right: 12, left: 12, bottom: 0}} onClick={(e: any) => e?.activePayload && onPin(e.activePayload[0].payload.ts)}>
          <defs><linearGradient id="rank-fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="var(--chart-us)" stopOpacity={0.4} /><stop offset="100%" stopColor="var(--chart-us)" stopOpacity={0.03} /></linearGradient></defs>
          <CartesianGrid {...GRID} />
          <XAxis dataKey="ts" type="number" domain={[pts.length === 1 ? now - 3600 : 'dataMin', 'dataMax']} {...AX} tickFormatter={lab} tickCount={6} />
          <YAxis dataKey="rank" reversed domain={[lo, hi]} hide />
          <Tooltip cursor={{stroke: 'var(--muted-foreground)', strokeDasharray: '3 3'}} content={<Tip title={l => md(l)} rows={p => [['순위', p.rank + '위', 'var(--chart-us)']]} />} />
          <Area baseValue={hi} fill="url(#rank-fill)" type="monotone" dataKey="rank" stroke="var(--chart-us)" strokeWidth={1.5} dot={false} activeDot={{r: 4}} isAnimationActive={false} className="cursor-pointer" />
          <ReferenceDot x={now} y={mk.rank} r={5} fill="var(--chart-us)" stroke="var(--card)" strokeWidth={2} />
          {pinned && <ReferenceDot x={pinned.ts} y={pinned.rank} r={5} fill="var(--card)" stroke="var(--chart-us)" strokeWidth={2} />}
        </AreaChart>
      </ResponsiveContainer>
    </div>
    <div className="grid grid-cols-2 divide-x divide-y rounded-lg border sm:grid-cols-4 sm:divide-y-0">
      {stat('최고', best + '위')}{stat('최저', worst + '위')}{stat('평균', avg.toFixed(1) + '위')}{stat('변동', moves + '회')}
    </div>
  </div>;
}

function HourlyDemand() {
  const A = useDesk('analytics?days=7');
  const hourly: any[] = A.data?.hourly || [];
  if (!hourly.length) return null;
  const fn = A.data?.funnel || {};
  return <Card title="시간대별 문의 · 정산 패턴 (최근 7일)" desc={`문의 ${num(fn.inquiries)}건 → 결제서 ${num(fn.checkouts)}건 → 정산 ${num(fn.settlements)}건 (전환율 ${fn.overall_pct ?? 0}%)`}>
    <div className="h-[210px]"><ResponsiveContainer>
      <ComposedChart data={hourly} margin={{top: 8, right: 8, left: 0, bottom: 0}}>
        <CartesianGrid {...GRID} />
        <XAxis dataKey="label" {...AX} interval={2} />
        <YAxis yAxisId="l" {...AX} width={32} allowDecimals={false} />
        <YAxis yAxisId="r" orientation="right" {...AX} width={32} allowDecimals={false} />
        <Tooltip cursor={{fill: 'var(--muted)'}} content={<Tip title={l => `${l} (KST)`} rows={p => [
          ['문의', `${num(p.inquiries)}건`, 'var(--chart-other)'],
          ['결제서', `${num(p.checkouts)}건`, 'var(--chart-sub)'],
          ['정산', `${num(p.settlements)}건`, 'var(--chart-us)'],
          ['전환율', `${p.conv_pct}%`],
        ]} />} />
        <Bar yAxisId="l" dataKey="inquiries" fill="var(--chart-other)" fillOpacity={0.35} radius={[4, 4, 0, 0]} maxBarSize={16} isAnimationActive={false} />
        <Bar yAxisId="l" dataKey="checkouts" fill="var(--chart-sub)" fillOpacity={0.7} radius={[4, 4, 0, 0]} maxBarSize={16} isAnimationActive={false} />
        <Line yAxisId="r" type="monotone" dataKey="settlements" stroke="var(--chart-us)" strokeWidth={2} dot={false} isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer></div>
  </Card>;
}

// competitor positioning: price gap to the market median × settlements; our shop in indigo
function Positioning({bm}: {bm: any[]}) {
  const data = bm.map(b => ({shop: b.shop, gap: +b.price_gap_pct || 0, settles: +b.settles || 0, people: +b.buyers || 0, rep: b.repeat_pct, us: b.shop === 'Hermes Shop'}));
  const tot = data.reduce((s, d) => s + d.settles, 0), us = data.find(d => d.us);
  const med = (a: number[]) => { const s = [...a].sort((p, q) => p - q); return s[Math.floor(s.length / 2)] || 0 };
  const my = med(data.map(d => d.settles));
  return <div className="grid gap-3">
    {us && <div className="grid grid-cols-3 divide-x rounded-lg border">
      <div className="px-4 py-3"><div className="text-xs text-muted-foreground">정산 점유율</div><div className="mt-0.5 text-lg font-semibold tnum">{pct(us.settles, tot)}</div></div>
      <div className="px-4 py-3"><div className="text-xs text-muted-foreground">가격 차이</div><div className="mt-0.5 text-lg font-semibold tnum">{us.gap > 0 ? '+' : ''}{us.gap}%</div></div>
      <div className="px-4 py-3"><div className="text-xs text-muted-foreground">정산 중앙값 대비</div><div className={cn('mt-0.5 text-lg font-semibold tnum', us.settles < my && 'text-destructive')}>{my ? (us.settles / my).toFixed(2) + '배' : '-'}</div></div>
    </div>}
    <div className="h-[280px]"><ResponsiveContainer>
      <ScatterChart margin={{top: 8, right: 12, left: 4, bottom: 4}}>
        <CartesianGrid {...GRID} vertical />
        <XAxis type="number" dataKey="gap" {...AX} tickFormatter={v => (v > 0 ? '+' : '') + v + '%'} label={{value: '시장 중간가 대비 가격', position: 'insideBottomRight', offset: -2, fontSize: 11, fill: 'var(--muted-foreground)'}} />
        <YAxis type="number" dataKey="settles" {...AX} width={44} tickFormatter={short} />
        <ZAxis type="number" dataKey="people" range={[40, 400]} />
        <ReferenceLine x={0} stroke="var(--muted-foreground)" strokeOpacity={0.5} />
        <ReferenceLine y={my} stroke="var(--muted-foreground)" strokeDasharray="4 4" strokeOpacity={0.5} />
        <Tooltip cursor={false} content={<Tip title={(_, d) => d.shop} rows={d => [['정산', num(d.settles) + '건'], ['가격 차이', (d.gap > 0 ? '+' : '') + d.gap + '%'], ['구매 손님', num(d.people) + '명'], ['재구매율', d.rep + '%']]} />} />
        <Scatter isAnimationActive={false} data={data.filter(d => !d.us)} fill="var(--chart-other)" fillOpacity={0.6} />
        <Scatter isAnimationActive={false} data={data.filter(d => d.us)} fill="var(--chart-us)" label={{dataKey: 'shop', position: 'top', fontSize: 12, fill: 'var(--chart-us)', fontWeight: 600}} />
      </ScatterChart>
    </ResponsiveContainer></div>
  </div>;
}

// ---- 실험 ----------------------------------------------------------------------------------------------------------------
const EXP_STATE: Record<string, [string, any]> = {open: ['진행 중', 'primary'], kept: ['유지', 'ok'], reverted: ['되돌림', 'warn']};
const EXP_M = ['시장 정산', '문의', '결제서', '정산'];
const nums4 = (s: any) => (String(s || '').match(/(\d+)\/(\d+)\/(\d+)\/(\d+)/) || []).slice(1).map(Number);
function judgeLeft(e: any) {
  const m = /^(\d\d):(\d\d)/.exec(e.judge || '');
  if (!m) return '';
  const at = new Date(e.at.replace(' ', 'T') + ':00+09:00'), j = new Date(at);
  j.setHours(+m[1], +m[2], 0, 0);
  if (j < at) j.setDate(j.getDate() + 1);
  const min = Math.round((+j - Date.now()) / 60000);
  return min > 0 ? `판정까지 ${min}분` : `판정 시각 ${e.judge} 지남`;
}
function Exp({d}: {d: any}) {
  const {st, go} = useRoute();
  const ex = (d.experiments || []).slice().reverse(), lr: string[] = d.learned || [];
  return <>
    <Card title="실험" desc="시장 정산 / 문의 / 결제서 / 정산" bodyClass="grid gap-3">
      {ex.length ? <DataTable head={[['변경 내용'], ['기간과 비교 기준'], ['전후 지표'], ['운영 결정'], ['효과 검증']]}>
        {ex.map((e: any) => { const a = nums4(e.baseline || (e.result || '').match(/(?:기준|이전) ([\d/]+)/)?.[1]), b = nums4(e.outcome), s = EXP_STATE[e.state] || [e.state, 'neutral'], live = e.state === 'open' && !e.veto;
          return <Row key={e.at} id={'exp:' + e.at} sel={st.sel} onOpen={id => go({sel: st.sel === id ? '' : id}, true)}>
            <Td className="min-w-[220px]"><span className="font-medium">{e.change || '-'}</span><Sub>{e.stage || ''} 단계, 가설: {e.diff || '-'}</Sub></Td>
            <Td className="whitespace-nowrap tnum">{e.at.slice(5)} → {e.judge || '?'}<Sub>{e.baseline_src || (a.length ? '결과 문구의 이전 값' : '기준 기록 없음')}</Sub></Td>
            <Td className="whitespace-nowrap text-[13px] tnum">{b.length ? EXP_M.map((m, i) => <div key={m}>{m} {a.length ? a[i] + '→' : ''}<b className="font-medium">{b[i]}</b></div>) : live ? '진행 중' : '-'}</Td>
            <Td><div className="flex flex-wrap gap-1"><Badge tone={s[1]}>{s[0]}</Badge>{e.veto && <Badge tone="fail">주인 거부: {e.veto === 'stop' ? '중단' : '되돌리기'}</Badge>}</div></Td>
            <Td>{live ? <span className="text-[13px]">{judgeLeft(e)}</span> : <Badge tone="outline">인과 미확인</Badge>}</Td>
          </Row> })}
      </DataTable> : <Note>실험 없음</Note>}
      <Note>전후 차이에는 시장 변화도 섞여 있음</Note>
    </Card>
    <Card title="운영 메모" desc="관찰 기록">
      {lr.length ? <><ul className="divide-y text-sm">{lr.map((x, i) => <li key={i} className="flex gap-3 py-2"><Badge>관찰</Badge><span>{x}</span></li>)}</ul>
        </> : <Note>없음</Note>}
    </Card>
  </>;
}

function expDetail(d: any, at: string, reload: () => void) {
  const e = (d.experiments || []).find((x: any) => x.at === at);
  if (!e) return null;
  const live = e.state === 'open' && !e.veto;
  return {title: e.change || '실험', body: <>
    <KV rows={[['단계', e.stage || '-'], ['가설', e.diff || '-'], ['바꾼 것', e.change || '-'], ['기간', `${e.at} → ${e.judge || '?'}${live ? ` (${judgeLeft(e)})` : ''}`],
      ['비교 기준', <>{e.baseline || '-'} <span className="font-mono text-xs text-muted-foreground">{e.baseline_src || ''}</span></>], ['결과', e.result || '결과 없음'],
      ['운영 결정', `${(EXP_STATE[e.state] || [e.state])[0]}${e.veto ? ', 주인 거부' : ''}`], ['효과 검증', '인과 미확인']]} />
    {(e.evidence || []).length > 0 && <Section title="원본 기록">{e.evidence.map((x: string, i: number) => <Raw key={i}>{x}</Raw>)}</Section>}
    {live && <Section title="주인 결정"><Veto at={e.at} reload={reload} /></Section>}
  </>};
}
function Veto({at, reload}: {at: string; reload: () => void}) {
  const [armed, setArmed] = useState(''), [busy, setBusy] = useState(false), [err, setErr] = useState('');
  const fire = async (action: string) => {
    if (armed !== action) return setArmed(action);
    setBusy(true); setErr('');
    try {
      await deskCall('veto', {exp: at, action});
      (window as any).miniapp?.chat(`[주인 거부] EXP ${at} ${action === 'stop' ? '중단' : '되돌리기'}`, me()).catch(() => {});
      reload();
    } catch (e: any) { setErr(e.message || String(e)) }
    setBusy(false); setArmed('');
  };
  return <div className="grid gap-2">
    <div className="flex gap-2">{[['stop', '중단'], ['revert', '되돌리기']].map(([k, l]) =>
      <Button key={k} disabled={busy} variant={armed === k ? 'primary' : 'outline'} onClick={() => fire(k)}>{armed === k ? '한 번 더 눌러 확정' : l}</Button>)}</div>
    {err && <p className="text-sm text-destructive">실패: {err}</p>}
    <Note>한 번 더 누르면 전송</Note>
  </div>;
}
const me = () => { try { return localStorage.getItem('miniapp-user') || 'owner' } catch { return 'owner' } };

function restockDetail(d: any, x: Rec | undefined, RQ: RQ, setRQ: (v: RQ) => void) {
  if (!x) return null;
  const r = x.r, [why, ...rest] = String(r.verdict || '').split(/:\s/), cond = rest.join(': ');
  const caps: [string, any][] = r.price_caps ? Object.entries(r.price_caps) : [];
  const wants = (d.wanted?.items || []).filter((w: any) => x.name.includes(w.item));
  return {title: x.name, body: <>
    <div className="grid gap-3">
      <div className="flex flex-wrap gap-1">{x.buy ? <Badge tone="primary">매입 추천</Badge> : <Badge>보류</Badge>}{x.low && <Badge tone="warn">재고 부족</Badge>}{x.noSample && <Badge tone="warn">시세 표본 부족</Badge>}</div>
      <KV rows={[['상품 ID', <span className="font-mono text-xs">{r.sku || r.item}</span>], ['현재 → 목표', `${x.held ?? '-'} → ${x.target ?? '-'}개`], ['추천 수량', <>{x.qty[0]} <span className="text-xs text-muted-foreground">{x.qty[1]}</span></>]]} />
    </div>
    <Section title="추천 이유"><p className="text-sm">{humanVars(why)}</p>{cond && <p className="text-sm"><span className="text-muted-foreground">조건</span> {humanVars(cond)}</p>}</Section>
    <Section title="가격 조건과 시세 표본">
      <KV rows={[...caps.map(([g, v]) => [`${g}등급 상한`, num(v)] as [string, any]), ['시장 중간가', r.median_b != null ? `${num(r.median_b)} (B등급)` : null], ['매입 원가', r.unit_cost != null ? num(r.unit_cost) : null],
        ['개당 순이익', r.net_margin != null ? num(r.net_margin) : null], ['시장 B등급 판매', r.market_b_settles_12h != null ? `${num(r.market_b_settles_12h)}건 (12시간)` : null]]} />
      {x.noSample && <p className="text-sm text-warning">시세 표본 부족: 시장 중간가가 없어 원가와 비교할 수 없습니다.</p>}
    </Section>
    <Section title="관련 문의와 거래"><KV rows={[['찾았는데 없던 손님', r.missed_buyers_24h != null ? `${num(r.missed_buyers_24h)}명 (24시간)` : null],
      ['손님 요청', r.asks_24h != null ? `${num(r.asks_24h)}건 (24시간)` : null], ['시장 판매', r.market_settles_24h != null ? `${num(r.market_settles_24h)}건 (24시간)` : null],
      ['우리 판매', r.our_sold_24h != null ? `${num(r.our_sold_24h)}개 (24시간)` : null], ['우리 폐기', r.our_expired_24h != null ? `${num(r.our_expired_24h)}개 (24시간)` : null],
      ...wants.map((w: any) => [`'${w.item}' 문의`, `${num(w.n)}번 (재고 없음, 24시간)`] as [string, any])]} /></Section>
    <Section title="근거"><KV rows={[['자동 점검', d.checks.at || '-']]} />{r.demand && <Raw>{r.demand}</Raw>}<Fold label="원문 보기"><Raw>{r.verdict || ''}</Raw></Fold></Section>
    <Request key={x.id} x={x} d={d} RQ={RQ} setRQ={setRQ} />
  </>};
}

const rqText = (x: Rec, d: any) => `[매입 검토 요청] ${x.name}${x.r.name ? ` (${x.r.item})` : ''}: 보유 ${x.held ?? '-'} / 목표 ${x.target ?? '-'}` +
  `${x.qty[0] !== '-' ? `, 추천 ${x.qty[0]}` : ''}${x.r.price_caps ? `, 가격 상한 ${Object.entries(x.r.price_caps).map(([g, v]) => g + ' ' + v).join(', ')}` : ''}` +
  `, 근거: ${x.ev[0]} (${x.ev[1]}), 자동 점검 ${d.checks.at}. 지금 매입할지 한도 안에서 판단해 줘`;
// confirm → sending → received (the agent's actual reply) or failed with retry; nothing here buys anything
function Request({x, d, RQ, setRQ}: {x: Rec; d: any; RQ: RQ; setRQ: (v: RQ) => void}) {
  const [confirm, setConfirm] = useState(false), [busy, setBusy] = useState(false);
  const st = x.rq;
  const send = async () => {
    setBusy(true); setConfirm(false);
    const check = d.checks.at;
    let next: RQ[string];
    try {
      const sdk = (window as any).miniapp;
      if (!sdk) throw new Error('미니앱 SDK를 불러오지 못했습니다');
      const a = await sdk.chat(rqText(x, d), me());
      if (a && a.error) throw new Error(a.error);
      next = {st: 'sent', at: Date.now() / 1000, check, reply: a?.reply || ''};
    } catch (e: any) { next = {st: 'fail', at: Date.now() / 1000, check, err: e.message || String(e)} }
    setRQ({...RQ, [x.id]: next}); setBusy(false);
  };
  const cancel = () => { setConfirm(false); if (st?.st === 'fail') { const n = {...RQ}; delete n[x.id]; setRQ(n) } };
  let body: React.ReactNode;
  if (busy) body = <p className="text-sm" role="status">보내는 중… 에이전트가 메시지를 받는 중입니다.</p>;
  else if (st && st.st !== 'fail') body = <>
    <p className="flex items-center gap-2 text-sm"><Badge tone="primary">검토 요청됨</Badge><span className="text-muted-foreground tnum">{md(st.at)}</span></p>
    {st.reply ? <><p className="text-xs text-muted-foreground">호가의 답</p><p className="whitespace-pre-wrap rounded-md bg-muted px-3 py-2 text-sm">{st.reply}</p></>
      : <Note>답 대기 중. 대화에서 확인</Note>}
    <a href="/" className="inline-flex h-9 w-max items-center rounded-md border px-3.5 text-sm font-medium hover:bg-muted">대화 화면 열기</a>
  </>;
  else if (confirm || st?.st === 'fail') body = <>
    {st?.st === 'fail' && <p className="text-sm text-destructive" role="alert">요청 실패: {st.err}</p>}
    <Note>보낼 내용</Note>
    <p className="whitespace-pre-wrap rounded-md bg-muted px-3 py-2 text-sm">{rqText(x, d)}</p>
    <div className="flex gap-2"><Button variant="primary" onClick={send}>{st?.st === 'fail' ? '다시 보내기' : '보내기'}</Button><Button onClick={cancel}>취소</Button></div>
  </>;
  else body = <><Button variant="primary" className="w-full" onClick={() => setConfirm(true)}>호가에게 매입 검토 요청</Button><Note>바로 매입하지 않음</Note></>;
  return <Section title="매입 검토 요청"><div className="grid gap-2.5 rounded-lg border px-4 py-3">{body}</div></Section>;
}
