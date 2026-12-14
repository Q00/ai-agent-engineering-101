'use client';
import dynamic from 'next/dynamic';
// everything reads the URL hash and the desk, so the page renders in the browser only
const Shell = dynamic(() => import('@/components/shell'), {ssr: false, loading: () => <div className="p-8 text-muted-foreground">불러오는 중…</div>});
export default function Page() { return <Shell /> }
