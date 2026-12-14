'use client';
// 개요 (Executive Overview): rank, operating profit, on-chain trust, conversion rate, actionable alerts,
// 24h hourly demand/settlement pulse, conversion funnel & drop-offs, SKU efficiency highlight, and Maroo cashflow.
import React from 'react';
import {ArrowRight, ShieldCheck} from 'lucide-react';
import {Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis} from 'recharts';
import {useDesk, useRoute, type View} from '@/lib/store';
import {cn, hhmm, num, pct, sgn, short, won} from '@/lib/util';
import {Badge, Button, Card, ErrorLine, Kpi, Note, Seg, Skeleton} from '@/components/ui';
import {AX, GRID, Legend, Tip} from '@/components/chart';
import {PageHead, Stale, WithDetail} from '@/components/shell';

const PERIODS: [string, string][] = [['1', '최근 24시간'], ['7', '최근 7일'], ['0', '라운드 전체']];

export default function Overview() {
  const {st, go, open} = useRoute();
  const days = st.d || '7';
  const A = useDesk('analytics?days=' + days);
  const T = useDesk('trust-paths');
  const an = A.data && String(A.data.days) === String(days) ? A.data : A.data;
  const tp = T.data;

  return <WithDetail detail={null} onClose={() => {}}>
    <div className="grid gap-6">
      <PageHead
        title="개요"
        desc="Hermes Shop 운영 상태, 전환 효율, Maroo 온체인 정합성을 한눈에 봅니다."
        asOf={an?.ts ? `데이터 ${hhmm(an.ts)} 기준` : ''}
        onRefresh={() => { A.reload(); T.reload(); }}
        busy={A.loading || T.loading}
        right={<Seg label="기간" value={days} options={PERIODS} onChange={d => go({d}, true)} />}
      />
      <Stale entries={[A, T]} onRetry={() => { A.reload(); T.reload(); }} />
      {!an ? (A.error ? <ErrorLine error={A.error} onRetry={A.reload} /> : <Skeleton rows={8} />) : <Body an={an} tp={tp} open={open} />}
    </div>
  </WithDetail>;
}

function Body({an, tp, open}: {an: any; tp: any; open: (v: View, patch?: Record<string, string>) => void}) {
  const ov = an.overview || {};
  const hourly: any[] = an.hourly || [];
  const fn = an.funnel || {};
  const drop = fn.dropoffs || {};
  const skus: any[] = an.sku_efficiency || [];
  const actions: any[] = ov.action_items || [];
  const cf = tp?.cashflow || {};

  const peakInq = hourly.reduce((a, b) => (b.inquiries > a.inquiries ? b : a), {label: '-', inquiries: 0});
  const peakSet = hourly.reduce((a, b) => (b.settlements > a.settlements ? b : a), {label: '-', settlements: 0});
  const coreSkus = skus.filter(x => x.net_profit > 0).slice(0, 4);
  const riskSkus = skus.filter(x => x.status === 'bleed' || x.waste_cost > 0).sort((a, b) => a.net_profit - b.net_profit).slice(0, 4);

  const fMax = Math.max(1, fn.inquiries || 0, fn.checkouts || 0, fn.settlements || 0);
  const fStages = [
    {label: '고객 문의', n: fn.inquiries || 0, sub: '유입 기준', color: 'var(--chart-other)'},
    {label: '결제서 발급', n: fn.checkouts || 0, sub: `문의 대비 ${fn.inq_to_chk_pct ?? 0}%`, color: 'var(--chart-sub)'},
    {label: '거래 정산', n: fn.settlements || 0, sub: `결제서 대비 ${fn.chk_to_settle_pct ?? 0}%`, color: 'var(--chart-us)'},
    {label: '온체인 검증 (최근)', n: fn.verified_onchain || 0, sub: `${num(fn.verified_onchain)}/${num(fn.checked_onchain)} 확인`, color: 'var(--success)'},
  ];

  return <>
    {/* 1. Executive KPIs */}
    <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
      <Kpi
        lead
        label="현재 시장 순위"
        value={ov.rank ? <>{num(ov.rank)}<span className="text-lg font-normal text-muted-foreground">/{num(ov.rank_of)}</span></> : '-'}
        sub={ov.rank_delta ? <span className={cn('font-semibold', ov.rank_delta > 0 ? 'text-success' : 'text-destructive')}>
          {ov.rank_delta > 0 ? `▲ ${ov.rank_delta}계단 상승` : `▼ ${Math.abs(ov.rank_delta)}계단 하락`}
        </span> : '직전 관측 대비 변동 없음'}
        onClick={() => open('shop', {tab: 'sales'})}
      />
      <Kpi
        lead
        label="영업이익"
        value={won(ov.operating)}
        tone={ov.operating < 0 ? 'neg' : ov.operating > 0 ? 'pos' : undefined}
        sub={<>매출 {won(ov.revenue)} · 마진 {ov.margin_pct}%</>}
        onClick={() => open('pnl', {d: String(an.days)})}
      />
      <Kpi
        label="Maroo 온체인 검증"
        value={ov.onchain_checked ? `${num(ov.onchain_verified)}/${num(ov.onchain_checked)}` : '-'}
        tone={ov.onchain_checked && ov.onchain_verified < ov.onchain_checked ? 'warn' : ov.onchain_checked ? 'pos' : undefined}
        sub={tp?.gap === 0 ? '장부 지갑과 잔액 일치 ✓' : tp?.gap != null ? `장부 차이 ${sgn(tp.gap)}` : '온체인 영수증 확인'}
        onClick={() => { location.href = '/#trust'; }}
      />
      <Kpi
        label="문의 → 정산 전환율"
        value={`${ov.conversion_pct ?? 0}%`}
        sub={`문의 ${num(fn.inquiries)}건 → 정산 ${num(fn.settlements)}건`}
        onClick={() => open('shop', {tab: 'sales'})}
      />
    </div>

    {/* 2. Hourly Demand/Settlement Pulse + Actionable Alerts */}
    <div className="grid gap-4 xl:grid-cols-12">
      <Card
        className="xl:col-span-8"
        title="24시간 시간대별 수요 · 정산 펄스"
        desc={`문의 피크 ${peakInq.label} (${num(peakInq.inquiries)}건) · 정산 피크 ${peakSet.label} (${num(peakSet.settlements)}건)`}
        action={<Legend items={[['문의', 'var(--chart-other)', true], ['결제서', 'var(--chart-sub)'], ['정산', 'var(--chart-us)']]} />}
      >
        <div className="h-[250px]">
          <ResponsiveContainer>
            <ComposedChart data={hourly} margin={{top: 8, right: 8, left: 0, bottom: 0}}>
              <CartesianGrid {...GRID} />
              <XAxis dataKey="label" {...AX} interval={2} />
              <YAxis yAxisId="l" {...AX} width={34} allowDecimals={false} />
              <YAxis yAxisId="r" orientation="right" {...AX} width={34} allowDecimals={false} />
              <Tooltip
                cursor={{fill: 'var(--muted)'}}
                content={<Tip title={l => `${l} (KST)`} rows={p => [
                  ['문의', `${num(p.inquiries)}건`, 'var(--chart-other)'],
                  ['결제서 발급', `${num(p.checkouts)}건`, 'var(--chart-sub)'],
                  ['실제 정산', `${num(p.settlements)}건`, 'var(--chart-us)'],
                  ['시간대 전환율', `${p.conv_pct}%`],
                  ['시간대 매출', won(p.revenue)],
                ]} />}
              />
              <Bar yAxisId="l" dataKey="inquiries" fill="var(--chart-other)" fillOpacity={0.35} radius={[4, 4, 0, 0]} maxBarSize={18} isAnimationActive={false} />
              <Bar yAxisId="l" dataKey="checkouts" fill="var(--chart-sub)" fillOpacity={0.7} radius={[4, 4, 0, 0]} maxBarSize={18} isAnimationActive={false} />
              <Line yAxisId="r" type="monotone" dataKey="settlements" stroke="var(--chart-us)" strokeWidth={2.2} dot={{r: 2.5}} activeDot={{r: 5}} isAnimationActive={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <Card
        className="xl:col-span-4"
        title="즉시 확인할 항목"
        desc="우선순위 높은 운영 이슈를 바로 열어 처리합니다"
        action={<Badge tone={actions.length ? 'warn' : 'ok'}>{actions.length ? `${actions.length}건` : '정상'}</Badge>}
      >
        {actions.length ? <ul className="grid gap-2.5">
          {actions.map((a, i) => <li key={i}>
            <button
              type="button"
              onClick={() => open((a.view || 'shop') as View, a.sel ? {sel: a.sel} : {})}
              className="group flex w-full items-start gap-3 rounded-xl border bg-background/60 px-3.5 py-3 text-left transition-colors hover:bg-muted cursor-pointer"
            >
              <Badge tone={a.severity === 'fail' ? 'fail' : 'warn'} className="mt-0.5 shrink-0">
                {a.severity === 'fail' ? '긴급' : '점검'}
              </Badge>
              <div className="min-w-0 flex-1">
                <div className="text-[13.5px] font-semibold leading-snug">{a.title}</div>
                {a.detail && <div className="mt-0.5 text-xs text-muted-foreground clamp2">{a.detail}</div>}
              </div>
              <ArrowRight size={15} className="mt-1 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:text-primary" />
            </button>
          </li>)}
        </ul> : <div className="rounded-xl bg-success-soft px-4 py-5 text-sm text-success font-medium">
          현재 긴급 경보나 적자·도구 오류가 없습니다.
        </div>}
      </Card>
    </div>

    {/* 3. Conversion Funnel + SKU Efficiency Snapshot */}
    <div className="grid gap-4 xl:grid-cols-12">
      <Card
        className="xl:col-span-6"
        title="전환 퍼널 & 이탈 원인"
        desc={`전체 전환율 ${fn.overall_pct ?? 0}% (문의 → 정산)`}
        action={<Button size="sm" variant="ghost" onClick={() => open('customers')}>고객 분석 →</Button>}
      >
        <div className="grid gap-3.5">
          {fStages.map(s => {
            const w = s.label.includes('온체인')
              ? (fn.checked_onchain ? (100 * (fn.verified_onchain || 0) / fn.checked_onchain) : 0)
              : Math.min(100, (100 * s.n) / fMax);
            return <div key={s.label} className="grid gap-1.5">
              <div className="flex items-baseline justify-between text-sm">
                <span className="font-medium">{s.label}</span>
                <span className="tnum"><b className="font-semibold">{num(s.n)}</b> <span className="text-xs text-muted-foreground ml-1">{s.sub}</span></span>
              </div>
              <div className="h-2.5 overflow-hidden rounded-full bg-muted">
                <div className="h-full rounded-full transition-all" style={{width: `${Math.max(s.n ? 3 : 0, w).toFixed(1)}%`, background: s.color}} />
              </div>
            </div>;
          })}
          <div className="mt-1 grid grid-cols-2 gap-2 border-t pt-3 sm:grid-cols-4">
            {[
              ['품절 안내', drop.out_of_stock_mentions || 0, 'warn'],
              ['반복 답변', drop.repeat_replies || 0, 'warn'],
              ['미해결 이슈', drop.open_issues || 0, 'fail'],
              ['결제서 미발급', drop.no_checkout_customers || 0, 'neutral'],
            ].map(([l, v, tone]: any) => <div key={l} className="rounded-xl bg-muted/60 px-3 py-2">
              <div className="text-[11.5px] text-muted-foreground">{l}</div>
              <div className={cn('mt-0.5 text-base font-semibold tnum', v > 0 && tone === 'fail' && 'text-destructive', v > 0 && tone === 'warn' && 'text-warning')}>{num(v)}</div>
            </div>)}
          </div>
        </div>
      </Card>

      <Card
        className="xl:col-span-6"
        title="SKU 수익 기여 vs 폐기 리스크"
        desc="매출총이익에서 폐기 손실을 뺀 순기여 기준"
        action={<Button size="sm" variant="ghost" onClick={() => open('pnl', {an: 'eff'})}>전체 SKU 효율 →</Button>}
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <div className="mb-2 text-xs font-semibold text-success">핵심 수익 SKU</div>
            {coreSkus.length ? <ul className="divide-y rounded-xl border">
              {coreSkus.map(x => <li key={x.sku} className="flex items-center justify-between gap-2 px-3 py-2 text-sm">
                <span className="min-w-0 truncate font-medium">{x.name}</span>
                <span className="shrink-0 tnum text-right">
                  <b className="text-success">+{num(x.net_profit)}</b>
                  <span className="block text-[11px] text-muted-foreground">마진 {x.margin_pct}%</span>
                </span>
              </li>)}
            </ul> : <Note>기간 내 흑자 상품 없음</Note>}
          </div>
          <div>
            <div className="mb-2 text-xs font-semibold text-destructive">폐기 · 적자 주의 SKU</div>
            {riskSkus.length ? <ul className="divide-y rounded-xl border">
              {riskSkus.map(x => <li key={x.sku} className="flex items-center justify-between gap-2 px-3 py-2 text-sm">
                <span className="min-w-0 truncate font-medium">{x.name}</span>
                <span className="shrink-0 tnum text-right">
                  <b className={x.net_profit < 0 ? 'text-destructive' : 'text-warning'}>{won(x.net_profit)}</b>
                  <span className="block text-[11px] text-muted-foreground">폐기 {won(x.waste_cost)}</span>
                </span>
              </li>)}
            </ul> : <Note>폐기 손실 품목 없음</Note>}
          </div>
        </div>
      </Card>
    </div>

    {/* 4. Maroo Cashflow & MeshKit Trust Summary */}
    {tp && <Card
      title={<span className="inline-flex items-center gap-2"><ShieldCheck size={17} className="text-primary" />Maroo 온체인 정산 · 자금 흐름</span>}
      desc={`네트워크 ${tp.network} · 최근 ${num(tp.checked)}건 중 ${num(tp.verified)}건 영수증 검증`}
      action={<a href="/#trust" className="text-xs font-semibold text-primary hover:underline">슈퍼앱 신뢰 경로 열기 ↗</a>}
    >
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        {[
          ['고객 정산 유입', won(cf.revenue_in), 'pos'],
          ['도매 매입 지출', '−' + num(cf.supply_out || 0), ''],
          ['폐기 · 수수료', '−' + num((cf.waste_out || 0) + (cf.fees_out || 0) + (cf.refunds_out || 0)), 'neg'],
          ['보유 재고 자산', won(cf.stock_value), ''],
          ['온체인 잔액', tp.balance != null ? won(tp.balance) : '-', ''],
        ].map(([l, v, tone]) => <div key={l} className="rounded-xl bg-muted/60 px-3.5 py-3">
          <div className="text-xs text-muted-foreground">{l}</div>
          <div className={cn('mt-1 text-lg font-semibold tnum', tone === 'pos' && 'text-success', tone === 'neg' && 'text-destructive')}>{v}</div>
        </div>)}
      </div>
      <Note>1,000 크레딧 = 1 tOKRW. 저장된 선호 메모리 규칙 {num(ov.preferences_count)}건이 에이전트 판단에 반영됩니다.</Note>
    </Card>}
  </>;
}
