'use client';
// 도구: tool / status / current-version test / recent errors / last run first; permission and total calls are secondary.
// Only 점검 필요 and 테스트 실패 get colour, so the repeated 사용 가능 stays quiet.
import React from 'react';
import {useDesk, useRoute} from '@/lib/store';
import {act, cn, hhmm, md, num, rel} from '@/lib/util';
import {Badge, Button, Card, Chip, Count, DataTable, ErrorLine, Fold, KV, Kpi, N, Note, Raw, Row, Search, Section, Select, Skeleton, Sub, Td, Toolbar} from '@/components/ui';
import {PageHead, Stale, WithDetail, refocus} from '@/components/shell';

const TOOL_DESC: Record<string, string> = {market_call: '시장 순위, 주문, 도매, 포럼을 읽기만 합니다', recall: '가게 파일과 손님 기록을 찾아 읽습니다',
  memory: '에이전트 메모(notes.md)의 섹션을 고칩니다', card_writer: '진열 카드를 다시 쓰고 포럼에 5분 간격으로 올립니다',
  review_slice: '벤치마크 격차, 응대기 소스, 사건 기록을 잘라 봅니다', stock_and_price: '시세 중간값으로 가격을 갱신하고 타임세일을 적용합니다',
  status: '실행 시작 때 퍼널, 정산, 잔고, 재고, 한도를 한 번에 확인합니다', a2a_handler: '손님 문의에 답하고 결제서를 발급합니다',
  pay_guard: '한도와 시세를 확인한 뒤 도매 매입을 결제합니다', settle_trace: '발급한 결제서 전후의 판매, 폐기 기록을 찾습니다',
  wholesale_card: '시장 기관(정산, 주문, 도매, 포럼)의 카드를 읽습니다', handler_recovery_scan: '응대기 복구용 파일 후보를 찾습니다 (읽기 전용)'};
const ACCESS: Record<string, string> = {read: '읽기 전용', write: '파일 쓰기', pay: '송금 가능'};
// MeshKit: a capability discloses what it reaches. Sending money or talking to a host off this machine needs the owner's consent.
const LOCAL = /^(127\.|localhost|0\.0\.0\.0)/;
const outside = (t: any): string[] => (t.network || []).filter((h: string) => !LOCAL.test(h));
const consent = (t: any): string[] => [...(t.access === 'pay' ? ['송금'] : []), ...(outside(t).length ? ['외부 통신'] : [])];
const ConsentMark = ({t}: {t: any}) => { const c = consent(t);
  return c.length ? <Badge tone={t.access === 'pay' ? 'warn' : 'outline'}>동의 필요: {c.join(', ')}</Badge> : null };
const lastTest = (t: any) => (t.versions || []).reduce((a: any, v: any) => (!a || v.ts > a.ts ? v : a), null);
const TF: Record<string, [string, (t: any) => any]> = {all: ['전체', () => true], check: ['점검 필요', t => t.state !== 'ok' || (lastTest(t) && !lastTest(t).passed)],
  err: ['최근 오류 있음', t => t.errors.length > 0], fresh: ['최근 1시간 실행', t => t.last && Date.now() / 1000 - t.last < 3600], consent: ['동의 필요', t => consent(t).length > 0]};
const TS: [string, string][] = [['recent', '최근 실행순'], ['errors', '오류 많은 순'], ['uses', '호출 많은 순'], ['name', '이름순']];

export default function Tools() {
  const {st, go} = useRoute();
  const T = useDesk('tools'), td = T.data;
  const close = () => { const s = st.sel; go({sel: ''}, true); refocus(s) };
  const t = td && st.sel ? td.tools.find((x: any) => x.name === st.sel) : null;
  return <WithDetail detail={t ? <Detail t={t} /> : null} title={t ? act(t.name)[0] : ''} onClose={close}>
    <div className="grid gap-5">
      <PageHead title="도구" desc={td ? `에이전트가 만든 기능 ${td.tools.length}개, 각 기능이 공개한 권한과 테스트 결과` : undefined} asOf={td?.ts ? `데이터 ${hhmm(td.ts)} 기준` : ''} onRefresh={T.reload} busy={T.loading} />
      <Stale entries={[T]} onRetry={T.reload} />
      {!td ? (T.error ? <ErrorLine error={T.error} onRetry={T.reload} /> : <Skeleton rows={8} />) : <Body all={td.tools} />}
    </div>
  </WithDetail>;
}

function Body({all}: {all: any[]}) {
  const {st, go} = useRoute();
  const q = st.q.trim().toLowerCase(), cnt = (k: string) => all.filter(TF[k][1]).length;
  const rows = all.filter((TF[st.f] || TF.all)[1]).filter(t => !st.a || t.access === st.a)
    .filter(t => !q || (t.name + act(t.name)[0] + (TOOL_DESC[t.name] || '') + t.description).toLowerCase().includes(q));
  rows.sort(st.s === 'uses' ? (a, b) => b.uses - a.uses : st.s === 'errors' ? (a, b) => b.errors.length - a.errors.length || (b.last || 0) - (a.last || 0)
    : st.s === 'name' ? (a, b) => a.name.localeCompare(b.name) : (a, b) => (b.last || 0) - (a.last || 0));
  const pick = (f: string) => go({f: st.f === f ? 'all' : f});
  const reset = () => go({f: 'all', q: '', a: ''});
  return <>
    <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
      <Kpi label="사용 가능" value={all.length - cnt('check')} sub={`등록 ${all.length}개`} onClick={() => go({f: 'all'})} on={st.f === 'all'} />
      <Kpi label="점검 필요" value={cnt('check')} sub="현황 서버 판정 또는 현재 버전 테스트 실패" onClick={() => pick('check')} on={st.f === 'check'} tone={cnt('check') ? 'warn' : undefined} />
      <Kpi label="최근 운영 오류" value={cnt('err')} sub="최근 600단계 안에 실패한 도구" onClick={() => pick('err')} on={st.f === 'err'} tone={cnt('err') ? 'neg' : undefined} />
      <Kpi label="최근 1시간 실행" value={cnt('fresh')} sub="도구 수" onClick={() => pick('fresh')} on={st.f === 'fresh'} />
    </div>
    <MeshAcpCard />
    <Card title="기능 목록" desc={undefined} bodyClass="grid gap-3">
      <Toolbar count={<Count shown={rows.length} total={all.length} unit="개" filtered={st.f !== 'all' || !!q || !!st.a} onReset={reset} />}>
        <Search value={st.q} onChange={q => go({q})} placeholder="도구 검색" />
        {Object.entries(TF).map(([k, [l]]) => <Chip key={k} on={st.f === k} onClick={() => go({f: k})}>{l}{k !== 'all' && <span className="tnum opacity-70">{cnt(k)}</span>}</Chip>)}
        <Select label="권한" value={st.a} onChange={a => go({a})} options={[['', '모든 권한'], ['read', '읽기 전용'], ['write', '파일 쓰기'], ['pay', '송금 가능']]} />
        <Select label="정렬" value={st.s} options={TS} onChange={s => go({s})} />
      </Toolbar>
      <DataTable head={[['도구'], ['상태'], ['현재 버전 테스트'], ['최근 운영 오류', 'text-right'], ['마지막 실행', 'text-right'], ['권한', 'hidden lg:table-cell'], ['누적 호출', 'text-right hidden lg:table-cell']]}
        empty={<>조건에 맞는 도구가 없습니다. <Button variant="link" onClick={reset}>필터 초기화</Button></>}>
        {rows.map(t => { const v = lastTest(t), bad = t.state !== 'ok';
          return <Row key={t.name} id={t.name} sel={st.sel} onOpen={id => go({sel: st.sel === id ? '' : id}, true)}>
            <Td className="min-w-[200px]"><span className="font-medium">{act(t.name)[0]}</span><Sub mono>{t.name} v{t.version || '-'}</Sub>
              <span className="mt-1 block text-xs text-muted-foreground">{TOOL_DESC[t.name] || t.description}</span>{consent(t).length > 0 && <span className="mt-1.5 block"><ConsentMark t={t} /></span>}</Td>
            <Td>{bad ? <Badge tone="warn">점검 필요</Badge> : <span className="text-muted-foreground">사용 가능</span>}</Td>
            <Td className="whitespace-nowrap">v{t.version || '-'} {v ? (v.passed ? <span className="text-muted-foreground">통과</span> : <Badge tone="fail">테스트 실패</Badge>) : <span className="text-muted-foreground">기록 없음</span>}</Td>
            <Td className={cn(N, t.errors.length && 'text-destructive')}>{t.errors.length ? `${t.errors.length}건` : <span className="text-muted-foreground">없음</span>}{t.errors.length > 0 && <Sub>{rel(t.errors.at(-1).ts)}</Sub>}</Td>
            <Td className={cn(N, 'text-muted-foreground')}>{rel(t.last)}</Td>
            <Td className="hidden whitespace-nowrap text-muted-foreground lg:table-cell">{ACCESS[t.access] || ACCESS.read}</Td>
            <Td className={cn(N, 'hidden text-muted-foreground lg:table-cell')}>{num(t.uses)}회<Sub>실패 {num(t.fails)}회</Sub></Td>
          </Row> })}
      </DataTable>
      <Note>운영 오류는 최근 600단계, 누적 호출은 전체 기간 기준</Note>
    </Card>
  </>;
}

function MeshAcpCard() {
  const M = useDesk('mesh');
  const m = M.data;
  if (!m) return null;
  const rs = m.routingSummary || {};
  return <Card
    title="MeshKit ACP 앱 · 라우팅 현황"
    desc={`레지스트리 ${m.registryMode || 'ocg-manifest'} · 연결된 앱 ${num((m.apps || []).length)}개`}
    action={<a href="/#apps" className="text-xs font-semibold text-primary hover:underline">슈퍼앱에서 호출 테스트 ↗</a>}
  >
    <div className="grid grid-cols-3 gap-3 text-sm">
      <div className="rounded-xl bg-muted/60 px-3.5 py-2.5"><div className="text-xs text-muted-foreground">발견된 ACP 앱</div><div className="mt-0.5 text-lg font-semibold tnum">{num((m.apps || []).length)}개</div></div>
      <div className="rounded-xl bg-muted/60 px-3.5 py-2.5"><div className="text-xs text-muted-foreground">오프체인 호출</div><div className="mt-0.5 text-lg font-semibold tnum">{num(rs.offchain || 0)}건</div></div>
      <div className="rounded-xl bg-muted/60 px-3.5 py-2.5"><div className="text-xs text-muted-foreground">온체인 결제 라우팅</div><div className="mt-0.5 text-lg font-semibold text-primary tnum">{num(rs.onchain || 0)}건</div></div>
    </div>
  </Card>;
}

function Detail({t}: {t: any}) {
  const v = lastTest(t), rate = t.uses ? (100 * (t.uses - t.fails) / t.uses).toFixed(1) : null;
  return <>
    <div className="grid gap-1.5"><p className="font-mono text-xs text-muted-foreground">{t.name} v{t.version || '-'}</p><ConsentMark t={t} /><p className="text-sm">{TOOL_DESC[t.name] || t.description || ''}</p>
      {TOOL_DESC[t.name] && <Fold label="원래 설명"><Raw>{t.description || '-'}</Raw></Fold>}</div>
    <Section title="현재 버전 테스트">
      {v ? <div className={cn('rounded-lg border px-4 py-3 text-sm', !v.passed && 'border-destructive/40 bg-destructive-soft')}>
        <div className="flex items-center gap-2">{v.passed ? <Badge tone="ok">통과</Badge> : <Badge tone="fail">실패</Badge>}<span>v{v.version}</span><span className="ml-auto text-xs text-muted-foreground tnum">{md(v.ts)}</span></div>
        {v.error && <p className="mt-2 text-destructive">{v.error}</p>}
      </div> : <Note>기록 없음</Note>}
    </Section>
    <Section title={`최근 운영 오류 (${t.errors.length})`}>{t.errors.length ? <ul className="divide-y text-sm">{t.errors.slice().reverse().map((e: any, i: number) =>
      <li key={i} className="flex gap-3 py-2"><time className="w-20 shrink-0 text-xs text-muted-foreground tnum">{md(e.ts)}</time><span className="[overflow-wrap:anywhere]">{e.error}</span></li>)}</ul>
      : <Note>없음</Note>}</Section>
    <Section title="실행 기록"><KV rows={[['누적 호출', `${num(t.uses)}회, 실패 ${num(t.fails)}회`], ['누적 성공률', rate != null ? rate + '% (전체 기간)' : '-'], ['마지막 실행', t.last ? md(t.last) : '-']]} /></Section>
    <Section title="권한과 영향 범위"><KV rows={[['권한', `${ACCESS[t.access] || ACCESS.read}${t.pay_limit ? `, 1회 최대 ${num(t.pay_limit)} 크레딧` : ''}`],
      ['네트워크', t.network.length ? t.network.join(', ') : '없음'], ['주인 동의', consent(t).length ? consent(t).join(', ') + ' (permission.yml에 공개됨)' : '필요 없음'], ['쓰는 파일', t.write.length ? t.write.join(', ') : '없음']]} /></Section>
    <Section title={`버전 기록 (${t.versions.length})`}>{t.versions.length ? <ul className="divide-y text-sm">{t.versions.slice().sort((a: any, b: any) => b.ts - a.ts).map((x: any, i: number) =>
      <li key={i} className="grid gap-1 py-2"><div className="flex items-center gap-3"><time className="w-20 text-xs text-muted-foreground tnum">{md(x.ts)}</time><span className="flex-1">v{x.version}</span>
        {x.passed ? <span className="text-xs text-muted-foreground">통과</span> : <Badge tone="fail">실패</Badge>}</div>{x.error && <Raw>{x.error}</Raw>}</li>)}</ul> : <Note>기록 없음</Note>}</Section>
  </>;
}
