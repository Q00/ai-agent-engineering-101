'use client';
// Unified MeshKit + Hermes Shop Analysis Shell (216px desktop sidebar with Agent Superapp handoff, crisp mobile nav, right detail drawer).
import React, {useEffect, useRef} from 'react';
import {ArrowUpRight, Bot, ChartNoAxesCombined, LayoutDashboard, RefreshCw, ShieldCheck, Store, Users, Wrench, X} from 'lucide-react';
import {NAMES, useCanonicalHash, useRoute, type View} from '@/lib/store';
import {cn, hhmm} from '@/lib/util';
import {Button} from './ui';
import Overview from '@/views/overview';
import Pnl from '@/views/pnl';
import Shop from '@/views/shop';
import Customers from '@/views/customers';
import Agent from '@/views/agent';
import Tools from '@/views/tools';

const NAV: [View, React.ElementType][] = [
  ['overview', LayoutDashboard],
  ['pnl', ChartNoAxesCombined],
  ['shop', Store],
  ['customers', Users],
  ['agent', Bot],
  ['tools', Wrench],
];
const VIEWS: Record<View, React.ComponentType> = {
  overview: Overview,
  pnl: Pnl,
  shop: Shop,
  customers: Customers,
  agent: Agent,
  tools: Tools,
};

export default function Shell() {
  useCanonicalHash();
  const {view, st, go} = useRoute();
  useEffect(() => { document.title = NAMES[view] + ' · Hermes Shop 분석'; }, [view]);
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.key !== 'Escape' || !st.sel || t?.matches?.('input,select,textarea')) return;
      e.preventDefault(); const sel = st.sel; go({sel: ''}, true); refocus(sel);
    };
    addEventListener('keydown', k); return () => removeEventListener('keydown', k);
  }, [st.sel, go]);
  const V = VIEWS[view];
  return <div className="min-h-dvh lg:grid lg:grid-cols-[224px_minmax(0,1fr)]">
    <aside className="border-b bg-card/90 backdrop-blur lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col lg:border-b-0 lg:border-r">
      <div className="flex h-15 items-center justify-between gap-2 px-4">
        <a href="#overview" className="flex items-center gap-2.5 min-w-0">
          <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-foreground text-background text-xs font-bold">H</span>
          <span className="min-w-0">
            <span className="block truncate text-[14px] font-semibold tracking-tight leading-tight">Hermes Shop</span>
            <span className="block text-[11px] text-muted-foreground leading-tight">MeshKit Analytics</span>
          </span>
        </a>
        <a href="/" className="inline-flex lg:hidden h-8 items-center gap-1 rounded-full border px-3 text-xs font-medium text-primary hover:bg-muted">
          Agent 앱 <ArrowUpRight size={13} />
        </a>
      </div>
      <nav aria-label="분석 메뉴" className="flex gap-1 overflow-x-auto px-3 pb-2.5 lg:flex-col lg:pb-0">
        {NAV.map(([v, Icon]) => <a key={v} href={'#' + v} aria-current={v === view ? 'page' : undefined}
          className={cn('flex h-9 shrink-0 items-center gap-2.5 rounded-xl px-3 text-[13.5px] font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground',
            v === view && 'bg-accent text-accent-foreground font-semibold')}><Icon size={16} aria-hidden />{NAMES[v]}</a>)}
      </nav>
      <div className="mt-auto hidden lg:grid gap-2 border-t p-3">
        <a href="/" className="flex items-center justify-between rounded-xl bg-primary px-3.5 py-2.5 text-[13px] font-semibold text-primary-foreground hover:opacity-90 transition-opacity">
          <span>Agent 슈퍼앱 열기</span>
          <ArrowUpRight size={15} />
        </a>
        <div className="grid grid-cols-2 gap-1.5">
          <a href="/#apps" className="flex items-center justify-center rounded-lg border bg-background px-2 py-1.5 text-xs font-medium text-muted-foreground hover:text-foreground">ACP 앱</a>
          <a href="/#trust" className="flex items-center justify-center gap-1 rounded-lg border bg-background px-2 py-1.5 text-xs font-medium text-muted-foreground hover:text-foreground"><ShieldCheck size={12} />신뢰경로</a>
        </div>
      </div>
    </aside>
    <main className="min-w-0"><V key={view} /></main>
  </div>;
}

export function refocus(id: string) {
  requestAnimationFrame(() => (document.querySelector(`[data-id="${CSS.escape(id)}"]`) as HTMLElement | null)?.focus());
}

export function PageHead({title, desc, right, tabs, asOf, onRefresh, busy}: {title: string; desc?: React.ReactNode; right?: React.ReactNode; tabs?: React.ReactNode; asOf?: string; onRefresh?: () => void; busy?: boolean}) {
  return <header className="grid gap-3">
    <div className="flex flex-wrap items-end gap-x-4 gap-y-2.5">
      <div className="min-w-0 flex-1">
        <h1 className="text-[28px] font-semibold tracking-[-0.03em] leading-tight">{title}</h1>
        {desc && <p className="mt-1 text-[13.5px] text-muted-foreground">{desc}</p>}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {asOf && <span className="text-xs text-muted-foreground tnum">{asOf}</span>}
        {right}
        {onRefresh && <Button size="sm" onClick={onRefresh} aria-label="새로고침" disabled={busy}><RefreshCw size={13} className={cn(busy && 'animate-spin')} />새로고침</Button>}
      </div>
    </div>
    {tabs}
  </header>;
}

export function WithDetail({children, detail, title, onClose}: {children: React.ReactNode; detail: React.ReactNode | null; title?: React.ReactNode; onClose: () => void}) {
  const close = useRef<HTMLButtonElement>(null), body = useRef<HTMLDivElement>(null);
  const open = detail != null;
  useEffect(() => {
    if (!open) return;
    body.current?.scrollTo(0, 0);
    if (innerWidth < 1280) close.current?.focus();
  }, [open, title]);
  return <div className={cn('xl:grid', open && 'xl:grid-cols-[minmax(0,1fr)_430px]')}>
    <div className="min-w-0 max-w-[1360px] px-4 py-6 sm:px-7 lg:px-9">{children}</div>
    {open && <aside aria-label="상세" className="fixed inset-0 z-30 flex flex-col bg-card sm:left-auto sm:w-[440px] sm:border-l sm:shadow-xl xl:sticky xl:top-0 xl:z-auto xl:h-dvh xl:w-auto xl:shadow-none">
      <div className="flex h-15 shrink-0 items-center gap-2 border-b px-5">
        <h2 className="min-w-0 flex-1 truncate text-[15px] font-semibold">{title}</h2>
        <Button ref={close as any} variant="ghost" size="sm" onClick={onClose} aria-label="상세 닫기 (Esc)"><X size={16} />닫기</Button>
      </div>
      <div ref={body} className="grid flex-1 content-start gap-6 overflow-y-auto px-5 py-5">{detail}</div>
    </aside>}
  </div>;
}

export function Stale({entries, onRetry}: {entries: {data?: any; error?: string; at?: number}[]; onRetry: () => void}) {
  const e = entries.find(x => x.error && x.data);
  if (!e) return null;
  return <div role="status" className="flex flex-wrap items-center gap-2 rounded-xl border border-warning/30 bg-warning-soft px-4 py-2.5 text-[13px] text-warning">
    갱신하지 못했습니다: {e.error}. {e.at ? hhmm(e.at) + '에 받은' : '이전'} 데이터를 보여 줍니다.
    <Button size="sm" onClick={onRetry}>다시 시도</Button>
  </div>;
}
