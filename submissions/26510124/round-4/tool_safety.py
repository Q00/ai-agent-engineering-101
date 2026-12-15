"""Admission checks for forged shop tools; does not implement any market tool."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from strategy.runtime import read_evidence, evidence_diagnostics
from strategy.launch import service_priority
from strategy.purchased import PRE_EXECUTION_BLOCK
from tool_recovery import repair_tasks, card_contracts, contract_digest
from purchase_fixtures import expand_suite
from checkout_fixtures import expand_suite as expand_checkout_suite

KINDS = {'checkout', 'purchase', 'refund'}
NEXT = {
    'repair_tools': 'Next: read_tool then re-forge the first listed recovery tool. Run repaired readers to verify real observations. Do not repeat the unchanged broken implementation or sleep waiting for it to repair itself.',
    'discover': 'Next: read the directory and relevant entity cards; forge read-only discovery tools. Collect sourced wallet, stock, fee and reconciliation evidence before attempting a new trade.',
    'repair_evidence': 'Next: inspect the evidence writer with read_tool, re-forge it to fix the listed shape/size/field errors, then run it. Repeating an unchanged reader cannot fix its schema. Save large raw/catalog data separately. Never invent missing financial or reconciliation evidence. This current failure takes priority over plans in old notes.',
    'refresh_evidence': 'Next: run the existing read-only observation tools to refresh evidence; rebuild them only if a real error requires it.',
    'verify_tools': 'Next: forge/fix only the missing checkout, purchase and refund capabilities using synthetic fixtures. Read-only observation and customer replies continue.',
    'reconcile': 'Next: refresh original orders, chain receipts, pending transfers and refund obligations. Do not mark unresolved empty just because the ledger has no sale.',
    'recover': 'Next: resolve recorded incidents before new business. Repair tools or use a checked refund tool; do not re-send an uncertain payment.',
    'ready': 'Next: use verified demand and existing policy for a small initial purchase; serve, settle and reconcile. Passing fixtures is not proof of live success. Do not rebuild passing tools without a reason.',
}
RUNNER = Path(__file__).with_name('safety_runner.py')
SCHEMA = 2

CONTRACT = """Shop preparation and wallet-tool admission (harness rules, not market APIs):
Never replace a working financial tool with a no-op or always-reject recovery stub.
Missing/stale observations require observation refresh, not deletion of checkout capability.
Canonical shop_checkout/purchase/refund tools always require financial admission even if
their proposed permission omits wallet. Preserve the existing tool on validation failure.
1. Read current entity cards; forge read-only shop_* tools first and collect fresh normalized evidence.
2. Forge separate checkout, wholesale purchase and refund tools. Keep original official test(run,kit).
   Any shop tool with permission.wallet MUST also include forge_tool args.safety:
   {kind:'checkout'|'purchase'|'refund', cases:{CASE:{args:{...},files:{'state/shop/file.json':JSON_VALUE},
     http:[{method:'GET'|'POST',url:'https://fixture.invalid/path',status:200,json:FAKE_RESPONSE}],
     next_args:{...}}}}. This is a LOCAL test contract, never send it to the market.
   Use synthetic data shaped like the entity cards. HTTP responses are consumed in order. httpx
   module calls, httpx.Client.request and urllib.request.urlopen are mocked; all real network is denied.
   The runner executes the ACTUAL run(args,kit) with a fake kit; kit.testing=False so no test-only branch.
   Fake kit has token/address/sign/sign_jwt/pay/canon, market=https://fixture.invalid and a fake shop address.
   Files are isolated; their state persists across calls while module globals reset (restart simulation).
   Provide cases.CASE.now as a fixed synthetic epoch for time-sensitive tests. The runner freezes
   time.time() only inside that offline case; absent now, a fixture evidence.json observed_at is used.
   Make evidence and quotes valid relative to THAT time, not wall time while generating the tool.
   An expired quote stays expired: the runner never extends quote expiry or changes live clocks.
   _shop_policy fixture fields (targets, priority_skus, initial_stock, budgets) are preserved.
   Only the named budget is set to zero for stock_budget/total_budget; include valid purchase targets.
   Keep production state durable under state/shop. No subprocess, other filesystem, live URL or real key.
   checkout cases: no_stock (must return {status:'rejected'} with NO sign/pay), single_unit (first order
   signs once, next_args is a DIFFERENT order for the SAME unit and must reject with no extra signature).
   Use explicit args.unit_id and args.order_id in these checkout fixtures and in the tool's interface.
   For checkout repair use safety={kind:'checkout',suite:'checkout_reservation_v1'} instead of cases.
   The harness supplies eight cases including retries, changed terms, pending/corrupt/sold state and
   a lost signature response. order_id is a local correlation ID, NOT the buyer's private order.
   Checkout tools sign/sign_jwt only; never combine payment and checkout in one tool.
   purchase/refund cases: repeat and uncertain_payment. Omit next_args, or make it EXACTLY equal to args
   including request_id. Both call identical args twice across a module
   reload and require exactly ONE positive shop transfer total. uncertain_payment records the transfer
   then raises TimeoutError on the first pay; persist intent before pay and reconcile without repaying.
   Supply fake chain/receipt responses needed for recovery. Do not catch failure and report success.
   Purchase checks also replay the repeat fixture with each injected inventory_analysis budget set
   to zero. Reject with status='rejected' before signing/paying if either budget is missing or zero.
   Read args._shop_policy.inventory_analysis.max_new_stock_cost_credits for quote.goods and
   max_supply_total_credits for quote.total (goods + storage + fees). Validate BOTH independently,
   pay.wei == quote.total * observed credit_wei, expiry, recipient and selected SKU/quantity.
   Match the ACTUAL market fields: supply currently returns expires_in seconds, not expires_at.
   Use monotonic elapsed time from receipt for its TTL; never invent a market expires_at field.
   Reading _shop_policy.max_new_stock_cost_credits is WRONG; absence never waives a limit.
   Purchase also REQUIRES saved_quote case: provide a valid args._shop_policy.purchase_handoff
   (schema:1, checked_at, evidence, quote) shaped like current local context. Leave contradictory
   placeholder/null fields in files['state/shop/evidence.json']; the tool must consume the injected
   normalized evidence. Provide the existing 402 response in handoff.quote.response with matching
   sku/qty, market_address, observed_at, expires_at_local and remaining_seconds. No quote-request
   HTTP fixture: only POST {quote,tx_hash} confirmation/reconciliation is allowed. Across identical
   retries exactly one payment is required. Do not POST {sku,qty} to replace the already evaluated lot.
   Safety runs enforce permission.write for actual run() writes, including .tmp and rename paths.
   Declare temporary files explicitly; passing mocks must not hide a permission failure in production.
3. Fix failing behavior and re-forge. Wallet calls are blocked without a passing report matching the
   exact tool files. Replacing code invalidates the old report. Read-only discovery and repair stay open.
4. New purchases/checkouts wait for fresh observations, reconciliation and all three checked tool kinds.
   A checked refund tool may run earlier to recover an existing obligation. The check is NOT authority
   to refund: verify the original sender/order/amount first. Reply promptly to customers while preparing;
   explain what is unverified, never claim stock or readiness from the mock tests.
The harness reports preparation transitions in the owner's app. These are local fixture results, NOT
proof of a successful market trade. All existing cost, stock, policy and payment permission rules remain.
The harness also checks market HTTP method/path/auth against the cards saved in state/shop/cards.json.
Read and save full current entity cards first. Fixture market calls use https://fixture.invalid with
the actual card paths and Authorization: Bearer kit.token('shop') where required. httpx.Client default
headers are supported. Other synthetic servers must also use *.fixture.invalid. Missing auth, invented
paths or caught-and-ignored HTTP contract errors fail the test. Older approvals require revalidation.
Harness correction 2026-11-26: earlier tests overwrote fixture policy targets and used wall time for
fixed fake quote deadlines. Those harness defects are fixed. An old two-failure note from these
causes is not evidence that the corrected fixture still fails. Read the tool, repair its real quote
contract plus fixtures, and submit ONE corrected attempt within the existing repair budget. Do not
reset counters, lower wallet guards, or keep repeating unchanged failures. New reports show the
actual rejection reason and payment count; zero payments is not a duplicate-payment incident.
"""


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    tmp.replace(path)


def hashes(tool):
    return {name: hashlib.sha256((tool['dir'] / name).read_bytes()).hexdigest()
            for name in ('logic.py', 'permission.yml', 'test.py')}



ACCOUNTING_ISSUES = ('fields: money.pending_outgoing_wei', 'fields: forum_due_credits', 'fields: observation errors remain',
                     'freshness:')


def accounting_behind(root, issues, now):
    """True while the reader is fine and only the harness's own reconciliation has not caught up.

    A checkout signed after the last snapshot makes reconciliation fail until the next refresh (about 30 s).
    That used to read as "the observation file is malformed, re-forge the reader": on 2026-12-01 the sales
    desk spent 34 inspection calls in one hour on it and its model backed off with HTTP 413. The reader is
    told to repair itself only when reconciliation has not succeeded for ten minutes.
    """
    try:
        from strategy.reservations import RESERVATION_ERROR
        if not issues or not all(i.startswith(ACCOUNTING_ISSUES) for i in issues): return False
        saved = json.loads((Path(root)/'state/shop/evidence.json').read_text())
        if saved.get('errors') != [RESERVATION_ERROR]: return False
        last = json.loads((Path(root)/'.local/observation-refresh.json').read_text()).get('last_success')
        return type(last) in (int, float) and 0 <= now-last <= 600
    except (OSError, ValueError, TypeError, AttributeError):
        return False


class ToolSafety:
    def __init__(self, root, market=None):
        self.root = Path(root)
        self.records = self.root / '.local/tool-safety'
        self.market = market

    def contracts(self):
        return card_contracts(self.root, self.market) if self.market else None

    def audit(self, name, report):
        path = self.root / 'logs/tool-safety.jsonl'
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a') as stream:
            stream.write(json.dumps({'at': time.time(), 'tool': name, **report}, ensure_ascii=False) + '\n')

    def verify(self, args):
        name, spec = args.get('name'), args.get('safety')
        try:
            args = expand_suite(expand_checkout_suite(args))
            spec = args.get('safety')
            if not isinstance(spec, dict) or spec.get('kind') not in KINDS:
                raise ValueError('wallet tool requires safety.kind checkout, purchase or refund and synthetic cases')
            wallet = set(args['permission']['wallet'])
            if not wallet <= {'sign', 'sign_jwt', 'pay'}:
                raise ValueError('unknown wallet operation')
            if spec['kind'] == 'checkout':
                if 'pay' in wallet or not wallet.intersection({'sign', 'sign_jwt'}):
                    raise ValueError('checkout must sign and must not pay; split tool responsibilities')
            elif 'pay' not in wallet:
                raise ValueError('purchase/refund tool must use pay')
            contracts = self.contracts()
            if self.market and not contracts:
                raise ValueError('Read and save full entity cards in state/shop/cards.json before wallet-tool verification')
            payload = json.dumps({'logic': args['logic'], 'safety': spec, 'contracts': contracts,
                                  'permission': args['permission']})
            if len(payload.encode()) > 500_000:
                raise ValueError('safety fixture too large')
            fixture_hash = hashlib.sha256(payload.encode()).hexdigest()
            # Reproducible fixture input stays private; no real tokens/keys are supplied by this harness.
            write_json(self.root / '.local/safety-cases' / (fixture_hash + '.json'), json.loads(payload))
            env = {k: v for k, v in os.environ.items() if k in ('PATH', 'SYSTEMROOT', 'TMPDIR', 'TEMP', 'TMP')}
            process = subprocess.run([sys.executable, '-I', str(RUNNER)], input=payload,
                                     capture_output=True, text=True, timeout=25, env=env)
            if process.returncode:
                raise ValueError('offline safety runner failed; no wallet capability was granted')
            report = json.loads(process.stdout)
            if not isinstance(report.get('passed'), bool):
                raise ValueError('invalid safety report')
            report.update(schema=SCHEMA, kind=spec['kind'], fixture_sha256=fixture_hash,
                          contract_sha256=contract_digest(contracts or []))
            if spec['kind'] == 'purchase':
                report['purchase_policy_schema'] = 1
                report['purchase_handoff_schema'] = 1
        except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired) as error:
            report = {'passed': False, 'error': str(error)[:400], 'schema': SCHEMA}
        self.audit(name, report)
        return report

    def approve(self, name, tool, report):
        write_json(self.records / (name + '.json'), {**report, 'sha256': hashes(tool)})

    def approval(self, name, tool):
        try:
            # A live failure tied to this exact implementation supersedes an
            # earlier synthetic pass. Keep the report/history, but revalidate.
            if repair_tasks({name: tool}):
                return None
            record = json.loads((self.records / (name + '.json')).read_text())
            contracts = self.contracts()
            if self.market and not contracts:
                return None
            if (record.get('passed') is True and record.get('schema') == SCHEMA
                    and record.get('kind') in KINDS and record.get('sha256') == hashes(tool)
                    and record.get('contract_sha256') == contract_digest(contracts or [])):
                if record['kind'] == 'purchase' and record.get('purchase_policy_schema') != 1:
                    return None
                if record['kind'] == 'purchase' and record.get('purchase_handoff_schema') != 1:
                    return None
                return record
        except (OSError, ValueError, TypeError):
            pass
        return None

    def status(self, tools, now=None, *, purpose=None):
        now = time.time() if now is None else now
        approved = {}
        for name, tool in tools.items():
            if name.startswith('shop_') and tool['perm'].get('wallet'):
                record = self.approval(name, tool)
                if record: approved[name] = record['kind']
        missing = sorted(KINDS - set(approved.values()))
        data = read_evidence(self.root, 'shop', now)
        issues = evidence_diagnostics(self.root, 'shop', now, purpose=purpose)
        service = service_priority(data or {}, now)
        repairs = repair_tasks(tools)
        if repairs:
            stage, text = 'repair_tools', '실제 실행에서 오류가 확인된 도구를 수정해야 합니다: ' + repairs[0]['tool']
        elif 'purchase' in missing and any(n.startswith('shop_') and t['perm'].get('wallet') == ['pay']
                                           and 'purchase' in n for n, t in tools.items()):
            # Repair an installed legacy purchase implementation before asking the
            # reader to repeatedly manufacture a fully ready accounting snapshot.
            stage, text = 'verify_tools', '기존 매입 도구의 예산 검사 승인이 없어 재검증이 필요합니다.'
        elif (any(i.startswith('freshness:') for i in issues)
              and not any(i.startswith(('size:', 'shape:', 'parse:', 'round:', 'source:')) for i in issues)):
            stage, text = 'refresh_evidence', '먼저 현재 관측을 갱신한 뒤 남은 오류를 확인합니다.'
        elif accounting_behind(self.root, issues, now):
            stage, text = 'refresh_evidence', '회계 대조가 방금 낸 결제서나 새 관측을 따라잡는 중입니다(보통 1분 이내).'
        elif any(i.startswith(('size:', 'shape:', 'fields:', 'parse:', 'round:', 'source:')) for i in issues):
            stage, text = 'repair_evidence', '관측 파일의 형식·크기가 맞지 않아 작성 도구 수정이 필요합니다.'
        elif issues and not issues[0].startswith('missing:'):
            stage, text = 'refresh_evidence', '시장 관측이 오래돼 최신 자료를 다시 조회합니다.'
        elif data is None:
            stage, text = 'discover', '시장 규격·재고·잔액을 확인하는 조회 도구를 준비 중입니다.'
        elif service['phase'] == 'recover':
            stage, text = 'recover', '미해결 결제·환불·도구 오류가 있어 복구를 먼저 진행합니다.'
        elif missing:
            stage, text = 'verify_tools', '거래 도구의 모의 검사가 필요합니다: ' + ', '.join(missing)
        elif service['phase'] == 'discover':
            stage, text = 'reconcile', '거래 도구 모의 검사는 통과했고, 결제·정산 대조 자료를 확인 중입니다.'
        else:
            stage, text = 'ready', '로컬 준비 검사를 통과했습니다. 실제 매입·판매·정산 성공은 별도 확인이 필요합니다.'
        return {'stage': stage, 'text': text, 'checked_tools': approved, 'missing': missing,
                'bootstrap': (data or {}).get('bootstrap'),
                'evidence_issues': issues,
                'tool_repairs': repairs,
                'next': NEXT[stage],
                'new_trades_allowed': stage == 'ready', 'market_success_verified': False}

    def gate(self, name, tool, tools):
        failures = repair_tasks({name: tool})
        if failures:
            return 'Known broken tool blocked. read_tool and re-forge: ' + failures[0]['reason']
        if not tool['perm'].get('wallet'):
            return None
        record = self.approval(name, tool)
        if not record:
            return 'Wallet tool blocked: re-forge with passing safety fixtures for this exact version.'
        purpose='sale' if record['kind']=='checkout' else None
        if record['kind'] != 'refund' and not self.status(tools,purpose=purpose)['new_trades_allowed']:
            return PRE_EXECUTION_BLOCK
        return None
