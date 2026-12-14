'use client';
// 손익: KPIs, then daily results (8 cols) next to the loss summary (4 cols), the item table the day selection filters,
// the waterfall as 손익 상세, and the calculation basis. Shopify-style drill-down: the waste summary opens the ledger rows.
import React from 'react';
import {Bar, BarChart, CartesianGrid, Cell, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis} from 'recharts';
import {useDesk, useRoute} from '@/lib/store';
import {dayLabel, dayShort, hhmm, md, mdD, num, pct, sgn, short, today, won, cn} from '@/lib/util';
import {Badge, Button, Card, Count, DataTable, ErrorLine, Fold, KV, Kpi, N, Note, Raw, Row, Search, Section, Seg, Select, Skeleton, Sub, Td, Toolbar} from '@/components/ui';
import {AX, FilterPill, GRID, Legend, Tip} from '@/components/chart';
import {PageHead, Stale, WithDetail, refocus} from '@/components/shell';

const PERIODS: [string, string][] = [['1', '오늘'], ['7', '7일'], ['0', '라운드 전체']];
const prevName = (d: string) => (d === '1' ? '어제' : `직전 ${d}일`);
const skuName = (x: any) => (x.name && x.name !== x.sku ? x.name : '이름 미확인 상품 (판매 기록 없음)');
const SORTS: [string, string][] = [['rev', '매출순'], ['profit', '이익순'], ['loss', '손실순'], ['margin', '마진순']];

export default function Pnl() {
  const {st, go} = useRoute();
  const P = useDesk('pnl?days=' + st.d), D = useDesk(st.day ? 'pnl?day=' + st.day : null);
  const p = P.data && P.data.days === +st.d ? P.data : null;                         // another period: show loading, not old numbers
  const src = st.day ? (D.data && D.data.day === st.day ? D.data : null) : p;
  const per = PERIODS.find(x => x[0] === st.d)![1];
  const close = () => { const s = st.sel; go({sel: ''}, true); refocus(s) };
  const det = p && src && st.sel ? detail(st.sel, src, st.day ? dayLabel(st.day) : per) : null;
  return <WithDetail detail={det && det.body} title={det && det.title} onClose={close}>
    <div className="grid gap-5">
      <PageHead title="손익" desc={p ? `${p.since ? `${mdD(p.since)}부터, ` : ''}단위 크레딧` : '크레딧'}
        asOf={p ? (p.ledger?.at ? `원장 ${hhmm(p.ledger.at)} 기준` : '원장 동기화 전') : ''} onRefresh={() => { P.reload(); D.reload() }} busy={P.loading}
        right={<Seg label="기간" value={st.d} options={PERIODS} onChange={d => go({d, day: '', sel: ''}, true)} />} />
      <Stale entries={[P]} onRetry={P.reload} />
      {!p ? (P.error ? <ErrorLine error={P.error} onRetry={P.reload} /> : <Skeleton rows={8} />) : <Body p={p} src={src} D={D} per={per} />}
    </div>
  </WithDetail>;
}

function Body({p, src, D, per}: {p: any; src: any; D: any; per: string}) {
  const {st, go} = useRoute();
  const t = p.total, pv = st.d !== '0' && p.prev && p.prev.revenue > 0 ? p.prev : null;
  const delta = (k: string, good = 1) => {
    if (!pv) return null;
    const d = t[k] - pv[k];
    return <span className={cn('font-medium', d * good > 0 && 'text-success', d * good < 0 && 'text-destructive')}>{d ? sgn(d) : '±0'} {prevName(st.d)} 대비</span>;
  };
  const opex = t.expire + t.fees + t.refunds;
  const waste = () => go({sel: 'waste'}, true);
  return <>
    <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
      <Kpi lead label="영업이익" value={won(t.operating)} tone={t.operating < 0 ? 'neg' : 'pos'} sub={<>{pct(t.operating, t.revenue)}{pv && <span className="ml-2">{delta('operating')}</span>}</>} />
      <Kpi label="매출" value={won(t.revenue)} sub={<>{num(p.counts.sales)}건{pv && <span className="ml-2">{delta('revenue')}</span>}</>} />
      <Kpi label="매출총이익" value={won(t.gross)} tone={t.gross < 0 ? 'neg' : undefined} sub={<>{pct(t.gross, t.revenue)}{pv && <span className="ml-2">{delta('gross')}</span>}</>} />
      <Kpi label="폐기 손실" value={won(t.expire)} sub={<>{num(p.counts.expires)}회, 매출의 {pct(t.expire, t.revenue)}{pv && <span className="ml-2">{delta('expire', -1)}</span>}</>}
        onClick={p.counts.expires ? waste : undefined} on={st.sel === 'waste'} />
    </div>
    <ChainProof ledger={p.credits} />
    <div className="grid gap-4 xl:grid-cols-12">
      <Card className="xl:col-span-8" title="손익 흐름" desc={per}>
        {t.revenue || opex ? <IncomeSankey t={t} items={p.items} onWaste={p.counts.expires ? waste : undefined} /> : <Note>기록 없음</Note>}
      </Card>
      <Card className="xl:col-span-4" title="손익계산서" desc={per}>
        <dl className="grid grid-cols-[1fr_auto_auto] gap-x-3 gap-y-2 text-sm tnum">
          {([['매출', t.revenue, ''], ['매출원가', -t.cogs, 'm'], ['매출총이익', t.gross, 's'], ['폐기 손실', -t.expire, 'w'], ['보관 수수료', -t.fees, 'm'],
            ...(t.refunds ? [['보증 환불', -t.refunds, 'm']] : []), ['영업이익', t.operating, 't']] as [string, number, string][]).map(([k, v, c]) =>
            <React.Fragment key={k}>
              <dt className={cn(c === 'm' || c === 'w' ? 'text-muted-foreground' : 'font-medium', (c === 's' || c === 't') && 'border-t pt-2', c === 't' && 'font-semibold')}>{k}</dt>
              <dd className={cn('text-right', (c === 's' || c === 't') && 'border-t pt-2', c === 'w' && 'text-destructive', c === 'm' && 'text-muted-foreground', c === 't' && 'font-semibold', c === 't' && v < 0 && 'text-destructive')}>{c === 'm' || c === 'w' ? '−' + num(-v) : won(v)}</dd>
              <dd className={cn('text-right text-xs text-muted-foreground', (c === 's' || c === 't') && 'border-t pt-2')}>{c ? pct(Math.abs(v), t.revenue, 0) : '100%'}</dd>
            </React.Fragment>)}
        </dl>
        <p className="mt-4 flex gap-4 text-xs text-muted-foreground tnum"><span>재고 {won(p.stock_value)}</span><span>지갑 {p.credits != null ? won(p.credits) : '-'}</span></p>
        {p.counts.expires > 0 && <Button className="mt-3 w-full" onClick={waste}>{st.day ? `${dayLabel(st.day)} 폐기 내역` : `폐기 내역 ${num(p.counts.expires)}건`}</Button>}
      </Card>
    </div>
    <Card title="일별 실적" desc={per}
      action={<div className="flex flex-wrap items-center gap-2">
        <Select label="날짜 선택" value={st.day} onChange={day => go({day, sel: ''}, true)} options={[['', '전체 날짜'], ...p.daily.map((d: any) => [d.day, dayLabel(d.day)] as [string, string])]} />
        <Seg label="지표" value={st.m} options={[['op', '영업이익'], ['rev', '매출']]} onChange={m => go({m})} />
      </div>}>
      {p.daily.length ? <Daily days={p.daily} m={st.m} sel={st.day} onPick={day => go({day: day === st.day ? '' : day, sel: ''}, true)} /> : <Note>기록 없음</Note>}
    </Card>
    {src && src.items.length > 1 && <Card title="상품 분석" desc={st.day ? dayLabel(st.day) : per}
      action={<Seg label="분석" value={st.an || 'abc'} options={[['abc', 'ABC 매출 집중도'], ['bcg', '판매량 × 마진'], ['eff', '효율 · 폐기 리스크']]} onChange={an => go({an})} />}>
      {(st.an || 'abc') === 'abc' ? <Pareto items={src.items} />
        : st.an === 'eff' ? <SkuEfficiency days={st.d} onPick={sku => go({sel: 'item:' + sku}, true)} />
        : <Matrix items={src.items} waste={src.waste} onPick={sku => go({sel: 'item:' + sku}, true)} />}
    </Card>}
    <Card title="상품별 손익" desc={st.day ? dayLabel(st.day) : per} bodyClass="grid gap-3"
      action={st.day ? <FilterPill label={`${dayShort(st.day)}만 보기`} onClear={() => go({day: ''}, true)} /> : undefined}>
      {src ? <Items all={src.items} /> : D.error ? <ErrorLine error={D.error} onRetry={D.reload} /> : <Skeleton rows={5} />}
    </Card>
    <Basis p={p} per={per} />
  </>;
}

// 12-10 MeshKit: completion is proven on Maroo (receipt status 1, to our wallet) + Trust Path cashflow bridge.
function ChainProof({ledger: l0}: {ledger: number | null}) {
  const C = useDesk('trust-paths'), c = C.data;
  if (!c) return C.error ? <ErrorLine error={C.error} onRetry={C.reload} /> : null;
  const ledger = l0 ?? c.ledger ?? null;
  const records: any[] = c.records || [], cf = c.cashflow || {};
  const gap = c.balance != null && ledger != null ? c.balance - ledger : null;
  return <Card
    title={<>Maroo 온체인 확인 <span className={cn('tnum', c.verified < c.checked && 'text-warning')}>{c.verified}/{c.checked}</span></>}
    desc={`Maroo 테스트넷, 최근 판매 ${c.checked}건의 송금 영수증과 자금 흐름 대조 (${hhmm(c.ts)} 기준)`}
    action={<a href="/#trust" className="text-xs font-semibold text-primary hover:underline">Trust Path 체인 보기 ↗</a>}
    bodyClass="grid gap-4"
  >
    {c.error && <p className="text-sm text-destructive">확인하지 못했습니다: {c.error}</p>}
    <dl className="grid grid-cols-2 gap-3 text-sm tnum sm:grid-cols-5">
      <div className="rounded-xl bg-muted/60 px-3.5 py-2.5"><dt className="text-xs text-muted-foreground">장부 지갑</dt><dd className="mt-0.5 text-base font-semibold">{ledger != null ? won(ledger) : '-'}</dd></div>
      <div className="rounded-xl bg-muted/60 px-3.5 py-2.5"><dt className="text-xs text-muted-foreground">온체인 잔액</dt><dd className="mt-0.5 text-base font-semibold">{c.balance != null ? won(c.balance) : '-'}</dd></div>
      <div className="rounded-xl bg-muted/60 px-3.5 py-2.5"><dt className="text-xs text-muted-foreground">정합성 차이</dt><dd className={cn('mt-0.5 text-base font-semibold', gap ? 'text-warning' : 'text-success')}>{gap == null ? '-' : gap ? sgn(gap) : '일치 ✓'}</dd></div>
      <div className="rounded-xl bg-muted/60 px-3.5 py-2.5"><dt className="text-xs text-muted-foreground">누적 정산 유입</dt><dd className="mt-0.5 text-base font-semibold text-success">{won(cf.revenue_in)}</dd></div>
      <div className="rounded-xl bg-muted/60 px-3.5 py-2.5"><dt className="text-xs text-muted-foreground">누적 도매 지출</dt><dd className="mt-0.5 text-base font-semibold">−{num(cf.supply_out || 0)}</dd></div>
    </dl>
    {records.length > 0 && <ul className="divide-y rounded-xl border text-sm">{records.slice(0, 10).map(x =>
      <li key={x.txHash} className="flex items-center gap-3 px-4 py-2.5">
        <span role="img" aria-label={x.isComplete ? '온체인 확인됨' : '온체인 확인 안 됨'} className={cn('w-4 text-center font-semibold', x.isComplete ? 'text-success' : 'text-warning')}>{x.isComplete ? '✓' : '!'}</span>
        <span className="min-w-0 flex-1 truncate font-medium">{x.item}{x.grade && <span className="text-muted-foreground font-normal"> {x.grade}</span>}</span>
        <Badge tone={x.isComplete ? 'ok' : 'warn'}>{x.isComplete ? '영수증 확인' : '대기'}</Badge>
        <span className="tnum font-medium">{won(x.amount)}</span>
        <time className="hidden w-24 text-right text-xs text-muted-foreground tnum sm:block">{md(x.ts)}</time>
        <a href={x.txUrl} target="_blank" rel="noreferrer" className="font-mono text-xs text-action hover:underline">{x.txHash.slice(0, 10)}…</a>
      </li>)}</ul>}
    <Note>단위 크레딧 (1,000 크레딧 = 1 tOKRW). 장부 지갑은 에이전트의 마지막 REVIEW 줄, 온체인 잔액은 Maroo에서 직접 읽은 가게 지갑입니다.</Note>
  </Card>;
}

function SkuEfficiency({days, onPick}: {days: string; onPick: (sku: string) => void}) {
  const A = useDesk('analytics?days=' + days);
  const rows: any[] = A.data?.sku_efficiency || [];
  if (!A.data) return A.error ? <ErrorLine error={A.error} onRetry={A.reload} /> : <Skeleton rows={4} />;
  if (!rows.length) return <Note>분석할 SKU 기록이 없습니다.</Note>;
  const badge = (s: string) => s === 'core' ? <Badge tone="ok">핵심 수익</Badge> : s === 'bleed' ? <Badge tone="fail">폐기·적자</Badge> : <Badge tone="warn">관찰</Badge>;
  return <div className="grid gap-3">
    <div className="grid grid-cols-3 gap-3 text-sm">
      <div className="rounded-xl border px-3.5 py-2.5"><div className="text-xs text-muted-foreground">핵심 수익 SKU</div><div className="mt-0.5 text-lg font-semibold text-success tnum">{rows.filter(r => r.status === 'core').length}개</div></div>
      <div className="rounded-xl border px-3.5 py-2.5"><div className="text-xs text-muted-foreground">관찰 SKU</div><div className="mt-0.5 text-lg font-semibold text-warning tnum">{rows.filter(r => r.status === 'watch').length}개</div></div>
      <div className="rounded-xl border px-3.5 py-2.5"><div className="text-xs text-muted-foreground">폐기·적자 SKU</div><div className="mt-0.5 text-lg font-semibold text-destructive tnum">{rows.filter(r => r.status === 'bleed').length}개</div></div>
    </div>
    <DataTable head={[['상품'], ['등급'], ['일 판매속도', 'text-right'], ['매출총이익', 'text-right'], ['폐기 손실', 'text-right'], ['폐기율', 'text-right'], ['폐기 후 순이익', 'text-right']]}>
      {rows.slice(0, 20).map(r => <Row key={r.sku} id={'eff:' + r.sku} sel="" onOpen={() => onPick(r.sku)}>
        <Td className="font-medium">{r.name}<Sub mono>{r.sku}</Sub></Td>
        <Td>{badge(r.status)}</Td>
        <Td className={N}>{r.velocity_per_day}개/일</Td>
        <Td className={N}>{won(r.gross_profit)}<Sub>마진 {r.margin_pct}%</Sub></Td>
        <Td className={cn(N, r.waste_cost > 0 && 'text-destructive')}>{r.waste_cost ? '−' + num(r.waste_cost) : '-'}</Td>
        <Td className={cn(N, r.waste_pct >= 20 && 'text-warning font-medium')}>{r.waste_pct}%</Td>
        <Td className={cn(N, 'font-semibold', r.net_profit < 0 ? 'text-destructive' : 'text-success')}>{won(r.net_profit)}</Td>
      </Row>)}
    </DataTable>
  </div>;
}

// Income statement Sankey: 매출 splits into 매출원가 and 매출총이익; 매출총이익 (plus the operating loss, when there is one)
// pays the operating costs and leaves 영업이익. Band widths are to scale.
type SNode = {id: string; label: string; v: number; col: number; color: string; loss?: boolean};
const clip = (s: string, n = 7) => (s.length > n ? s.slice(0, n) + '…' : s);
function IncomeSankey({t, items, onWaste}: {t: any; items?: any[]; onWaste?: () => void}) {
  const C = {rev: 'var(--chart-us)', profit: 'var(--success)', cost: 'var(--destructive)'};
  const gross = Math.max(0, t.gross), op = Math.max(0, t.operating), opex = t.expire + t.fees + t.refunds;
  const fromGross = Math.min(gross, opex), fromLoss = opex - fromGross;
  // revenue sources: top 3 items + the rest
  const top = (items || []).filter(x => x.revenue > 0).sort((x, y) => y.revenue - x.revenue).slice(0, 3);
  const rest = t.revenue - top.reduce((a, x) => a + x.revenue, 0);
  const src: SNode[] = top.length ? [...top.map((x, i) => ({id: 'i' + i, label: clip(x.name), v: x.revenue, col: 0, color: C.rev})),
    {id: 'etc', label: '그 외 상품', v: rest, col: 0, color: C.rev}] : [];
  const nodes: SNode[] = [...src,
    {id: 'rev', label: '매출', v: t.revenue, col: 1, color: C.rev},
    {id: 'gross', label: '매출총이익', v: gross, col: 2, color: C.profit},
    {id: 'cogs', label: '매출원가', v: t.cogs, col: 2, color: C.cost},
    {id: 'lossin', label: '영업손실', v: fromLoss, col: 2, color: C.cost, loss: true},
    {id: 'op', label: '영업이익', v: op, col: 3, color: C.profit},
    {id: 'opex', label: '영업비용', v: opex, col: 3, color: C.cost},
    {id: 'expire', label: '폐기 손실', v: t.expire, col: 4, color: C.cost},
    {id: 'fees', label: '보관 수수료', v: t.fees, col: 4, color: C.cost},
    {id: 'refunds', label: '보증 환불', v: t.refunds, col: 4, color: C.cost},
  ].filter(n => n.v > 0);
  const has = new Set(nodes.map(n => n.id));
  const links = ([...src.map(n => [n.id, 'rev', n.v]), ['rev', 'gross', gross], ['rev', 'cogs', t.cogs], ['gross', 'op', op], ['gross', 'opex', fromGross],
    ['lossin', 'opex', fromLoss], ['opex', 'expire', t.expire], ['opex', 'fees', t.fees], ['opex', 'refunds', t.refunds]] as [string, string, number][])
    .filter(([a, b, v]) => v > 0 && has.has(a) && has.has(b));
  const used = [...new Set(nodes.map(n => n.col))].sort(), W = 1000, H = 360, NW = 14, GAP = 54;
  const X = Object.fromEntries(used.map((c, i) => [c, 150 + i * (690 / (used.length - 1))]));
  const cols = used.map(c => nodes.filter(n => n.col === c));
  const k = Math.min(...cols.map(c => (H - GAP * (c.length - 1)) / c.reduce((s, n) => s + n.v, 0)));
  const pos: Record<string, {y: number; h: number; out: number; in: number}> = {};
  cols.forEach(c => { const tot = c.reduce((s, n) => s + n.v * k, 0) + GAP * (c.length - 1); let y = (H - tot) / 2;
    for (const n of c) { pos[n.id] = {y, h: n.v * k, out: 0, in: 0}; y += n.v * k + GAP } });
  const nodeOf = (id: string) => nodes.find(n => n.id === id)!;
  const f = (v: number) => v.toFixed(1);
  const click = (id: string) => (id === 'expire' && onWaste ? onWaste : undefined);
  const halo = {paintOrder: 'stroke', stroke: 'var(--card)', strokeWidth: 4, strokeLinejoin: 'round'} as React.CSSProperties;
  const last = used.at(-1);
  return <div className="overflow-x-auto">
    <svg viewBox={`0 -52 ${W} ${H + 72}`} className="w-full min-w-[680px]" role="img"
      aria-label={'손익 흐름: ' + nodes.map(n => `${n.label} ${num(n.v)}`).join(', ')}>
      <defs><pattern id="loss-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <rect width="6" height="6" fill={C.cost} opacity="0.15" /><line x1="0" y1="0" x2="0" y2="6" stroke={C.cost} strokeWidth="2" opacity="0.45" /></pattern></defs>
      {links.map(([s, d, v]) => { const a = pos[s], b = pos[d], h = v * k, x0 = X[nodeOf(s).col] + NW, x1 = X[nodeOf(d).col], y0 = a.y + a.out, y1 = b.y + b.in, m = (x0 + x1) / 2;
        a.out += h; b.in += h;
        const tgt = nodeOf(d), sn = nodeOf(s), c = sn.col === 0 ? C.rev : tgt.color;
        return <path key={s + d} d={`M${f(x0)} ${f(y0)} C${f(m)} ${f(y0)} ${f(m)} ${f(y1)} ${f(x1)} ${f(y1)} L${f(x1)} ${f(y1 + h)} C${f(m)} ${f(y1 + h)} ${f(m)} ${f(y0 + h)} ${f(x0)} ${f(y0 + h)}Z`}
          fill={sn.loss ? 'url(#loss-hatch)' : c} fillOpacity={sn.loss ? 1 : 0.22} onClick={click(d)} className={click(d) ? 'cursor-pointer hover:opacity-80' : ''}>
          <title>{sn.label} → {tgt.label} {num(v)}</title></path> })}
      {nodes.map(n => { const q = pos[n.id], x = X[n.col], side = n.col === used[0] ? 'l' : n.col === last ? 'r' : 't';
        const tx = side === 'l' ? x - 10 : side === 'r' ? x + NW + 10 : x + NW / 2, anchor = side === 'l' ? 'end' : side === 'r' ? 'start' : 'middle';
        const y1 = side === 't' ? q.y - 28 : q.y + q.h / 2 - 5, y2 = y1 + 20, big = n.id === 'rev' || n.id === 'gross' || n.id === 'op' || n.id === 'opex';
        return <g key={n.id} onClick={click(n.id)} className={click(n.id) ? 'cursor-pointer' : ''}>
          <rect x={x} y={q.y} width={NW} height={Math.max(2, q.h)} rx={2} fill={n.loss ? 'url(#loss-hatch)' : n.color} stroke={n.loss ? C.cost : 'none'} />
          <text x={tx} y={y1} textAnchor={anchor} fontSize={big ? 19 : 16} fontWeight={600} fill={n.loss ? C.cost : n.color} style={halo}><title>{n.label}</title>{n.label}</text>
          <text x={tx} y={y2} textAnchor={anchor} fontSize={big ? 18 : 15} fontWeight={big ? 600 : 500} fill={n.color === C.rev && n.col === 0 ? 'var(--muted-foreground)' : n.color} className="tnum" style={halo}>
            {num(n.v)} <tspan fontSize={13} fontWeight={400} fill="var(--muted-foreground)">{pct(n.v, t.revenue, 0)}</tspan></text>
        </g> })}
    </svg>
  </div>;
}

// ABC analysis: items by revenue, cumulative share; A = first 80% of revenue, B = next 15%, C = the rest
function Pareto({items}: {items: any[]}) {
  const rows = items.filter(x => x.revenue > 0).sort((a, b) => b.revenue - a.revenue), tot = rows.reduce((s, x) => s + x.revenue, 0);
  let cum = 0;
  const data = rows.map((x, i) => { const before = cum; cum += x.revenue; const share = 100 * cum / tot;
    return {i: i + 1, name: x.name, rev: x.revenue, cum: share, cls: before / tot < 0.8 ? 'A' : before / tot < 0.95 ? 'B' : 'C'} });
  const n = (c: string) => data.filter(d => d.cls === c).length, s = (c: string) => data.filter(d => d.cls === c).reduce((a, d) => a + d.rev, 0);
  const color: Record<string, string> = {A: 'var(--chart-us)', B: 'var(--chart-sub)', C: 'var(--chart-other)'};
  return <div className="grid gap-3">
    <div className="grid grid-cols-3 gap-2">{['A', 'B', 'C'].map(c => <div key={c} className="rounded-lg border px-3 py-2.5">
      <div className="flex items-center gap-1.5 text-xs text-muted-foreground"><span className="h-2 w-2 rounded-[2px]" style={{background: color[c]}} />{c}등급</div>
      <div className="mt-0.5 text-lg font-semibold tnum">{n(c)}개 <span className="text-sm font-normal text-muted-foreground">매출 {pct(s(c), tot, 0)}</span></div></div>)}</div>
    <div className="h-[240px]"><ResponsiveContainer>
      <ComposedChart data={data} margin={{top: 8, right: 4, left: 4, bottom: 0}}>
        <CartesianGrid {...GRID} />
        <XAxis dataKey="i" {...AX} tickFormatter={i => (i === 1 || i % 5 === 0 ? i : '')} interval={0} />
        <YAxis yAxisId="l" {...AX} width={44} tickFormatter={short} />
        <YAxis yAxisId="r" orientation="right" {...AX} width={36} domain={[0, 100]} ticks={[0, 50, 80, 100]} tickFormatter={v => v + '%'} />
        <ReferenceLine yAxisId="r" y={80} stroke="var(--muted-foreground)" strokeDasharray="4 4" strokeOpacity={0.6} />
        <Tooltip cursor={{fill: 'var(--muted)'}} content={<Tip title={(_, d) => d.name} rows={d => [['매출', won(d.rev), color[d.cls]], ['누적 비중', d.cum.toFixed(1) + '%'], ['등급', d.cls]]} />} />
        <Bar yAxisId="l" dataKey="rev" radius={[3, 3, 0, 0]} maxBarSize={28}>{data.map(d => <Cell key={d.i} fill={color[d.cls]} />)}</Bar>
        <Line yAxisId="r" dataKey="cum" type="monotone" stroke="var(--foreground)" strokeWidth={1.5} dot={false} isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer></div>
  </div>;
}

// product matrix: units sold × gross margin, split at the medians; bubble size = waste cost
const QUAD: [string, string][] = [['주력', '많이 팔리고 마진 높음'], ['박리다매', '많이 팔리고 마진 낮음'], ['틈새', '적게 팔리고 마진 높음'], ['재검토', '적게 팔리고 마진 낮음']];
function Matrix({items, waste, onPick}: {items: any[]; waste: any[]; onPick: (sku: string) => void}) {
  const w = Object.fromEntries((waste || []).map((x: any) => [x.sku, x.cost]));
  const data = items.filter(x => x.revenue > 0).map(x => ({sku: x.sku, name: x.name, units: x.units, margin: 100 * x.profit / x.revenue, waste: w[x.sku] || 0, profit: x.profit}));
  const med = (a: number[]) => { const s = [...a].sort((p, q) => p - q); return s.length ? s[Math.floor(s.length / 2)] : 0 };
  const mu = med(data.map(d => d.units)), mm = med(data.map(d => d.margin));
  const quad = (d: any) => (d.units >= mu ? (d.margin >= mm ? 0 : 1) : d.margin >= mm ? 2 : 3);
  const qColor = ['var(--chart-us)', 'var(--chart-sub)', 'var(--success)', 'var(--chart-loss)'];
  return <div className="grid gap-3">
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">{QUAD.map(([l, d], i) => <div key={l} className="rounded-lg border px-3 py-2.5" title={d}>
      <div className="flex items-center gap-1.5 text-xs text-muted-foreground"><span className="h-2 w-2 rounded-full" style={{background: qColor[i]}} />{l}</div>
      <div className="mt-0.5 text-lg font-semibold tnum">{data.filter(x => quad(x) === i).length}개</div></div>)}</div>
    <div className="h-[280px]"><ResponsiveContainer>
      <ScatterChart margin={{top: 8, right: 12, left: 4, bottom: 4}}>
        <CartesianGrid {...GRID} vertical />
        <XAxis type="number" dataKey="units" name="판매" {...AX} allowDecimals={false} label={{value: '판매 수량', position: 'insideBottomRight', offset: -2, fontSize: 11, fill: 'var(--muted-foreground)'}} />
        <YAxis type="number" dataKey="margin" name="마진" {...AX} width={44} tickFormatter={v => v + '%'} />
        <ZAxis type="number" dataKey="waste" range={[50, 500]} />
        <ReferenceLine x={mu} stroke="var(--muted-foreground)" strokeDasharray="4 4" strokeOpacity={0.5} />
        <ReferenceLine y={mm} stroke="var(--muted-foreground)" strokeDasharray="4 4" strokeOpacity={0.5} />
        <Tooltip cursor={false} content={<Tip title={(_, d) => d.name} rows={d => [['판매', d.units + '개'], ['마진', d.margin.toFixed(1) + '%'], ['매출총이익', won(d.profit)], ['폐기 원가', won(d.waste)]]} />} />
        <Scatter isAnimationActive={false} data={data} onClick={(d: any) => onPick(d.sku)} className="cursor-pointer">{data.map(d => <Cell key={d.sku} fill={qColor[quad(d)]} fillOpacity={0.7} />)}</Scatter>
      </ScatterChart>
    </ResponsiveContainer></div>
  </div>;
}

function Daily({days, m, sel, onPick}: {days: any[]; m: string; sel: string; onPick: (d: string) => void}) {
  const td = today(), key = m === 'rev' ? 'revenue' : 'operating';
  const color = (d: any) => (m === 'rev' ? 'var(--chart-us)' : d.operating < 0 ? 'var(--chart-loss)' : 'var(--chart-us)');
  const Tick = ({x, y, payload}: any) => <g transform={`translate(${x},${y})`}>
    <text dy={12} textAnchor="middle" fontSize={12} fill={payload.value === sel ? 'var(--foreground)' : 'var(--muted-foreground)'} fontWeight={payload.value === sel ? 600 : 400}>{dayShort(payload.value)}</text>
    {payload.value === td && <text dy={26} textAnchor="middle" fontSize={11} fill="var(--muted-foreground)">집계 중</text>}
  </g>;
  return <div className="grid gap-2">
    <div className="h-[260px]">
      <ResponsiveContainer>
        <BarChart data={days} margin={{top: 8, right: 4, left: 4, bottom: 8}} onClick={(e: any) => e?.activeLabel && onPick(e.activeLabel)}>
          <CartesianGrid {...GRID} />
          <XAxis dataKey="day" {...AX} tick={<Tick />} height={34} interval={0} />
          <YAxis {...AX} width={44} tickFormatter={short} />
          <ReferenceLine y={0} stroke="var(--muted-foreground)" strokeOpacity={0.5} />
          <Tooltip cursor={{fill: 'var(--muted)'}} content={<Tip title={l => `${dayLabel(l)}${l === td ? ' (집계 중)' : ''}`} rows={d => [['매출', won(d.revenue), 'var(--chart-us)'], ['영업이익', won(d.operating), d.operating < 0 ? 'var(--chart-loss)' : 'var(--chart-us)'], ['판매', num(d.sales ?? d.units ?? 0) + '건']].filter(r => r[1] !== '0건') as any} />} />
          <Bar dataKey={key} radius={[3, 3, 3, 3]} maxBarSize={36} className="cursor-pointer">
            {days.map(d => <Cell key={d.day} fill={color(d)} fillOpacity={d.day === td ? 0.4 : sel && d.day !== sel ? 0.35 : 1} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
    <Legend items={m === 'rev' ? [['매출', 'var(--chart-us)'], ['오늘 (집계 중)', 'var(--chart-us)', true]] : [['영업이익', 'var(--chart-us)'], ['영업손실', 'var(--chart-loss)'], ['오늘 (집계 중)', 'var(--chart-us)', true]]} />
  </div>;
}

function Items({all}: {all: any[]}) {
  const {st, go} = useRoute();
  const q = st.q.trim().toLowerCase();
  const rows = all.filter(x => (!q || (x.name + ' ' + x.sku).toLowerCase().includes(q)) && (!st.loss || x.profit < 0));
  const m = (x: any) => (x.revenue ? x.profit / x.revenue : -Infinity);
  rows.sort(st.s === 'profit' ? (a, b) => b.profit - a.profit : st.s === 'loss' ? (a, b) => a.profit - b.profit : st.s === 'margin' ? (a, b) => m(b) - m(a) : (a, b) => b.revenue - a.revenue);
  const mx = Math.max(1, ...all.map(x => Math.abs(x.profit))), losers = all.filter(x => x.profit < 0).length;
  const open = (id: string) => go({sel: st.sel === id ? '' : id}, true);
  return <>
    <Toolbar count={<Count shown={rows.length} total={all.length} unit="개" filtered={!!(q || st.loss)} onReset={() => go({q: '', loss: ''})} />}>
      <Search value={st.q} onChange={q => go({q})} placeholder="상품 검색" />
      <Select label="정렬" value={st.s} options={SORTS} onChange={s => go({s})} />
      <label className="inline-flex h-8 cursor-pointer items-center gap-2 rounded-md border border-dashed px-2.5 text-[13px] font-medium text-muted-foreground has-checked:border-solid has-checked:border-primary has-checked:bg-accent has-checked:text-accent-foreground">
        <input type="checkbox" className="accent-[var(--primary)]" checked={!!st.loss} onChange={e => go({loss: e.target.checked ? '1' : ''})} />적자 상품만 {losers}
      </label>
    </Toolbar>
    {!all.length ? <Note>판매 없음</Note> :
      <DataTable head={[['상품'], ['판매', 'text-right'], ['매출', 'text-right'], ['매출원가', 'text-right hidden md:table-cell'], ['매출총이익', 'text-right'], ['이익률', 'text-right']]}
        empty={<>조건에 맞는 상품이 없습니다. <Button variant="link" onClick={() => go({q: '', loss: ''})}>필터 초기화</Button></>}>
        {rows.map(x => <Row key={x.sku} id={'item:' + x.sku} sel={st.sel} onOpen={open}>
          <Td className="min-w-[220px]"><span className="font-medium">{x.name}</span><Sub mono>{x.sku}</Sub></Td>
          <Td className={N}>{num(x.units)}</Td>
          <Td className={N}>{won(x.revenue)}</Td>
          <Td className={cn(N, 'hidden text-muted-foreground md:table-cell')}>{won(x.cogs)}</Td>
          <Td className={cn(N, x.profit < 0 && 'text-destructive')}>
            {won(x.profit)}
            <span className="relative mt-1.5 block h-1 w-24 ml-auto rounded-full bg-muted" aria-hidden>
              <i className={cn('absolute top-0 h-full rounded-full', x.profit < 0 ? 'bg-destructive' : 'bg-primary')}
                style={{[x.profit < 0 ? 'right' : 'left']: '50%', width: (50 * Math.abs(x.profit) / mx).toFixed(1) + '%'}} />
            </span>
          </Td>
          <Td className={cn(N, x.profit < 0 && 'text-destructive')}>{pct(x.profit, x.revenue)}</Td>
        </Row>)}
      </DataTable>}
    <Note>영업비용은 상품별로 나누지 않음</Note>
  </>;
}

function Basis({p, per}: {p: any; per: string}) {
  const {st} = useRoute(), L = p.ledger || {};
  return <details className="rounded-lg border bg-card px-5 py-4 text-sm">
    <summary className="cursor-pointer font-semibold">계산 기준</summary>
    <div className="mt-3"><KV rows={[
      ['기간', <>{per}{p.since ? `: ${mdD(p.since)}부터` : ': 라운드 시작부터'} 지금까지 (현지 시각 자정 기준){st.d !== '0' ? `. 비교는 ${prevName(st.d)}, 직전 기간 매출이 있을 때만 표시` : ''}</>],
      ['단위', '크레딧 (시장 안에서 쓰는 화폐. 원화가 아닙니다)'],
      ['매출', '우리 가게 정산(settle) 금액의 합'],
      ['매출원가', '팔린 단위 하나하나의 매입가 (그 단위를 들여온 공급 기록의 총액 ÷ 수량)'],
      ['영업비용', '폐기 원가(expire) + 공급 때 낸 보관료와 수수료 + 보증 환불(broken)'],
      ['제외', '모델 토큰 비용 (크레딧이 아님), 아직 안 팔린 재고의 매입액 (비용이 아니라 재고 자산)'],
      ['데이터', <>시장 공개 원장 {num(L.rows)}행 (seq {num(L.seq)}까지){L.at ? `, ${md(L.at)} 동기화` : ''}. 오늘은 아직 집계 중입니다.
        {L.error && <span className="text-warning"> 마지막 동기화 오류: {L.error}</span>}{L.rows === 0 && ' 현황 서버가 원장을 처음 읽는 중이면 몇 분 뒤에 채워집니다.'}</>],
    ]} /></div>
  </details>;
}

function detail(id: string, src: any, per: string): {title: string; body: React.ReactNode} | null {
  if (id === 'waste') {
    const tot = src.waste.reduce((a: number, w: any) => a + w.cost, 0);
    return {title: `폐기 내역 (${per})`, body: <>
      <KV rows={[['폐기 원가', `${num(tot)} 크레딧`], ['폐기 횟수', `${num(src.counts.expires)}번`], ['상품 수', `${src.waste.length}개`]]} />
      <Section title="상품별">{src.waste.length ? <ul className="divide-y text-sm">{src.waste.map((w: any) =>
        <li key={w.sku} className="flex gap-3 py-2"><span className="min-w-0 flex-1">{skuName(w)}<Sub mono>{w.sku}</Sub></span><span className="tnum whitespace-nowrap">{num(w.units)}개, <span className="text-destructive">−{num(w.cost)}</span></span></li>)}</ul>
        : <Note>폐기 없음</Note>}</Section>
      <Section title={`원장 기록 (최근 ${src.waste_rows.length}건)`}><ul className="divide-y text-sm">{src.waste_rows.map((r: any, i: number) =>
        <li key={i} className="flex gap-3 py-2"><time className="w-20 shrink-0 text-xs text-muted-foreground tnum">{md(r.ts)}</time>
          <span className="min-w-0 flex-1">{r.skus.map(skuName).join(', ')}<Fold label="단위 ID"><Raw>{r.units.join('\n')}</Raw></Fold></span>
          <span className="tnum text-destructive">−{num(r.cost)}</span></li>)}</ul></Section>
    </>};
  }
  if (id.startsWith('item:')) {
    const sku = id.slice(5), x = src.items.find((i: any) => i.sku === sku), w = src.waste.find((i: any) => i.sku === sku);
    if (!x) return {title: '상품', body: <Note>판매 없음</Note>};
    return {title: x.name, body: <>
      <Section title={`${per} 손익`}><KV rows={[['판매', `${num(x.units)}개`], ['매출', won(x.revenue)], ['매출원가', won(x.cogs)],
        ['매출총이익', <span className={cn(x.profit < 0 && 'text-destructive')}>{won(x.profit)} ({pct(x.profit, x.revenue)})</span>],
        ['평균 판매가', won(x.revenue / x.units)], ['평균 매입가', won(x.cogs / x.units)]]} /></Section>
      <Section title="같은 기간 폐기">{w ? <p className="text-sm">{num(w.units)}개, 원가 {num(w.cost)} 크레딧 (마지막 {md(w.last)})</p> : <Note>없음</Note>}</Section>
      <Section title="식별자"><p className="font-mono text-xs">{sku}</p></Section>
    </>};
  }
  return null;
}
