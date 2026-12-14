'use client';
// One chart grammar for every view (shadcn/ui Charts): light horizontal grid, a zero line, 12px axes, one tooltip style.
import React from 'react';
import {cn} from '@/lib/util';

export const AX = {tickLine: false, axisLine: false, tick: {fontSize: 12, fill: 'var(--muted-foreground)'}} as const;
export const GRID = {vertical: false, stroke: 'var(--border)', strokeDasharray: '0'} as const;

export function Tip({active, payload, label, title, rows}: {active?: boolean; payload?: any[]; label?: any; title?: (label: any, p: any) => React.ReactNode; rows: (p: any) => [string, React.ReactNode, string?][]}) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return <div className="min-w-40 rounded-md border bg-card px-3 py-2 text-xs shadow-md">
    <div className="mb-1 font-medium">{title ? title(label, p) : label}</div>
    {rows(p).map(([k, v, color], i) => <div key={i} className="flex items-center gap-2 py-0.5">
      {color && <span className="h-2 w-2 rounded-[2px]" style={{background: color}} />}
      <span className="text-muted-foreground">{k}</span><span className="ml-auto pl-3 font-medium tnum">{v}</span>
    </div>)}
  </div>;
}
export function Legend({items}: {items: [string, string, boolean?][]}) {
  return <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">{items.map(([l, c, light]) =>
    <span key={l} className="inline-flex items-center gap-1.5"><span className={cn('h-2.5 w-2.5 rounded-[3px]', light && 'opacity-40')} style={{background: c}} />{l}</span>)}</div>;
}
// the filter a chart selection applied, with a way out (Vercel / Plausible filter pattern)
export function FilterPill({label, onClear}: {label: React.ReactNode; onClear: () => void}) {
  return <span className="inline-flex h-7 items-center gap-1 rounded-md border border-primary bg-accent pl-2.5 pr-1 text-xs font-medium text-accent-foreground">
    {label}<button type="button" onClick={onClear} aria-label="필터 해제" className="inline-flex h-5 w-5 items-center justify-center rounded-sm hover:bg-primary/10 cursor-pointer">×</button>
  </span>;
}
