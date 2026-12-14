'use client';
// Page state lives in the URL hash (#view?key=value): back, reload and shared links restore filters and open panels.
import {useCallback, useEffect, useState, useSyncExternalStore} from 'react';
import {deskCall} from './util';

export const DEF = {
  overview: {d: '7', sel: ''},
  pnl: {d: '7', day: '', q: '', s: 'rev', loss: '', m: 'op', an: 'abc', sel: ''},
  shop: {tab: 'stock', f: 'all', q: '', s: 'rank', sel: '', w: ''},
  customers: {f: 'all', q: '', s: 'recent', n: '25', sel: ''},
  agent: {tab: 'run', f: 'all', q: '', t: 'all', w: '', c: '', sel: ''},
  tools: {f: 'all', q: '', a: '', s: 'recent', sel: ''},
};
export type View = keyof typeof DEF;
export type St = Record<string, string>;
export const NAMES: Record<View, string> = {
  overview: '개요',
  pnl: '손익',
  shop: '가게 운영',
  customers: '고객',
  agent: '에이전트',
  tools: '도구 · ACP',
};

function parse(): {view: View; st: St} {
  if (typeof window === 'undefined') return {view: 'overview', st: {...DEF.overview}};
  const [p0, qs = ''] = location.hash.slice(1).split('?');
  const v0 = decodeURIComponent(p0);
  let v = v0 as string, extra: St = {};
  if (v.startsWith('customer=')) { v = 'customers'; extra = {sel: v0.slice(9)}; }
  else if (v === 'dash') v = 'shop';
  else if (v === 'harness' || v === 'run') v = 'agent';
  else if (v === 'activity') { v = 'agent'; extra = {tab: 'activity'}; }
  if (!(v in DEF)) v = 'overview';
  const p = Object.fromEntries(new URLSearchParams(qs));
  const d = DEF[v as View] as St;
  const st: St = {...d};
  for (const k of Object.keys(d)) if (k in p) st[k] = p[k];
  return {view: v as View, st: {...st, ...extra}};
}
export function hashOf(view: View, st: St) {
  const p = new URLSearchParams();
  for (const [k, d] of Object.entries(DEF[view] as St)) if (st[k] !== d && st[k] !== '' && st[k] != null) p.set(k, st[k]);
  return '#' + view + (p.toString() ? '?' + p : '');
}
let snap = parse(), key = '';
const subs = new Set<() => void>();
function refresh() { const n = parse(), k = JSON.stringify(n); if (k !== key) { key = k; snap = n; subs.forEach(f => f()); } }
if (typeof window !== 'undefined') {
  addEventListener('popstate', refresh); addEventListener('hashchange', refresh);
  key = JSON.stringify(snap);
}
export function navigate(view: View, st: St, push = false) {
  const h = hashOf(view, st);
  if (h !== location.hash) history[push ? 'pushState' : 'replaceState'](null, '', h);
  refresh();
}
export function useRoute() {
  const r = useSyncExternalStore(f => { subs.add(f); return () => subs.delete(f); }, () => snap, () => snap);
  const go = useCallback((patch: St, push = false) => navigate(r.view, {...r.st, ...patch}, push), [r]);
  const open = useCallback((view: View, patch: St = {}) => navigate(view, {...(DEF[view] as St), ...patch}, true), []);
  return {...r, go, open};
}
export function useCanonicalHash() {
  useEffect(() => { refresh(); history.replaceState(null, '', hashOf(snap.view, snap.st)); }, []);
}

type Entry = {data?: any; error?: string; at?: number; loading?: boolean};
const cache = new Map<string, Entry>();
const listeners = new Set<() => void>();
let tick = 0;
async function fetchKey(path: string) {
  const e = cache.get(path) || {};
  cache.set(path, {...e, loading: true});
  try { cache.set(path, {data: await deskCall(path), at: Date.now() / 1000}); }
  catch (err: any) { cache.set(path, {...e, loading: false, error: err.message || String(err)}); }
  tick++; listeners.forEach(f => f());
}
export const reloadAll = (paths: string[]) => Promise.all(paths.map(fetchKey));
export function useDesk(path: string | null, every = 60000): Entry & {reload: () => void} {
  useSyncExternalStore(f => { listeners.add(f); return () => listeners.delete(f); }, () => tick, () => tick);
  useEffect(() => {
    if (!path) return;
    fetchKey(path);
    const t = setInterval(() => { if (!document.hidden) fetchKey(path); }, every);
    const v = () => { if (!document.hidden) fetchKey(path); };
    document.addEventListener('visibilitychange', v);
    return () => { clearInterval(t); document.removeEventListener('visibilitychange', v); };
  }, [path, every]);
  const e = (path && cache.get(path)) || {};
  return {...e, reload: () => path && fetchKey(path)};
}
export function useLocal<T>(name: string, init: T): [T, (v: T) => void] {
  const [v, setV] = useState<T>(init);
  useEffect(() => { try { const s = localStorage.getItem(name); if (s) setV(JSON.parse(s)); } catch {} }, [name]);
  return [v, (x: T) => { setV(x); try { localStorage.setItem(name, JSON.stringify(x)); } catch {} }];
}
