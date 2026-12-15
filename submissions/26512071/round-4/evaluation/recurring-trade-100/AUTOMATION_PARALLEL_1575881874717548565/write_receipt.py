"""Writes ENGINEERING_RECEIPT.json (hashes of staged sources and evidence). Stage-local writes only."""
import datetime
import hashlib
import json
from pathlib import Path

S = Path(__file__).resolve().parent
ROOT = S.parents[2]
STAGED = ['scope_amendment_guard.py', 'scope_routing.py', 'scope_quote_gate.py', 'scope_forge_gate.py',
          'scope_launch_gated.py', 'scope_apply.py', 'test_scope_amendment.py', 'test_scope_routing.py',
          'test_scope_forge_gate.py', 'MARKET_GENERATION_BRIEF_scope_restock_100a.md', 'APPROVAL_TEMPLATE.json',
          'write_receipt.py', 'NEXT_OWNED_INTEGRATION_BRIEF.md']
EVIDENCE = ['RUN_original27.txt', 'RUN_scope_amendment.txt', 'RUN_scope_routing.txt', 'RUN_scope_forge_gate.txt',
            'PREFLIGHT.stdout.json', 'MIGRATION_COPY_PROOF.json', 'COMMANDS.txt', 'CHECKPOINT-1.json']


def h(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def tail(p):
    return [x for x in Path(p).read_text(encoding='utf-8', errors='replace').splitlines() if x.strip()][-2:]


R = {
    'schema': 'scope-amendment-engineering-receipt-v1',
    'model': 'claude-opus-5-5',
    'author_scope': 'engineering only (reject-only safety/routing); no SKU choice, no price, no demand interpretation',
    'at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'accepted': False, 'execution_accepted': False,
    'parent_receipt_recovery': 'Hermes repaired factual receipt metadata after exact Opus correction/finalizer saved artifacts but exited error_max_turns (26/11). No safety/business implementation replaced by parent.',
    'worker_outcomes': {'engineering': 'exit0', 'correction': 'error_max_turns:26', 'finalizer': 'error_max_turns:11'},
    'staged_files': {f: h(S / f) for f in STAGED},
    'evidence_files': {f: h(S / f) for f in EVIDENCE},
    'production_changed_files': [],
    'original_guard_sha256': h(ROOT / 'recurring_trade_guard.py'),
    'results': {f: tail(S / f) for f in EVIDENCE[:4]} | {
        'launcher_preflight': 'ok=true (TEST gate); live scope gate slots original=OPEN correction=OPEN',
        'migration_on_readonly_copy_of_real_ledger': 'pre==post; canonical sha == SOURCE_BASELINE c3f666...ffccc; '
        'init 220c8154419839e0ba505ae653543794; spent 17088820000000000000; remaining 82911180000000000000; '
        'production DB bytes unchanged'},
    'design': {
        'same_db': '.kit/recurring_trade_100_v1.sqlite3; same authority row/init/marker. Migration appends '
                   'scope_amendment (1 row), amend_revocations, snapshots, market_decisions, amend_intents, amend_outcomes + triggers in '
                   'ONE transaction, then separate anchor .amend1.json. Refuses missing/unprovisioned/corrupt/foreign/'
                   're-migrate; verifies authority/intents/outcomes canonical snapshot pre == post.',
        'global_invariants_in_sqlite': 'BEFORE INSERT triggers on intents (unmodified original guard) and amend_intents: '
                   'lifetime 100 tOKRW all-in over both tables (exact split-decimal arithmetic), unresolved in either '
                   'blocks both, actual elapsed spacing >=1800s plus review slot / quote / nonce unique across both, revoked/empty amendment blocks the new '
                   'route at DB level. Single SQLite write lock = one transaction domain for both routes.',
        'reuse_of_frozen_guard': 'imports rg constants/SCOPE/_strict_int/regexes/RecurringLedger.connect (marker + '
                   'authority check) and gas_budget_guard.normalize. rg._admit is hard-bound to the intents table, '
                   'ELIGIBLE_SKUS and restock_records, so it cannot be reused for new SKUs without monkeypatching; it is '
                   'never patched and the old route still runs it verbatim.',
        'immutable_scope_read_conflict': 'authority.scope keeps the 3 SKUs forever. rg.snapshot() and runtime status read '
                   'only `intents` and would overstate remaining after a new-route buy: use '
                   'AmendmentLedger.global_snapshot(). The triggers make the original admission fail closed '
                   '(GuardUnavailable, nothing signed) when the combined line or a new-route UNKNOWN applies.',
        'trusted_snapshot_binding': 'official only when written by this module\'s own fetcher (pinned https catalog '
                   'URL / owned demand_facts.collect). Caller-supplied fetch or dict => provenance fixture, refused by '
                   'the production reader. Raw bytes + sha immutable. Not a cryptographic market attestation '
                   '(process-trust boundary: whoever can write the DB file can lie).',
        'sku_authorization': 'per admission: exactly one catalog match in an accepted fresh catalog snapshot AND cited '
                   'observation ids present + current in an accepted demand snapshot; original 3 SKUs refused on the '
                   'new route; immutable market_decisions row binds SKU/conditions/resale/source+catalog hashes; no caller grant. Production official writer INERT and SQL trigger blocks non-fixture decisions until owned consumer integration.',
        'conditions': 'grade/max_credits/min_life_s stay null when not stated; explicit ones must match the same quote.',
    },
    'tests_required_by_brief': {
        'original27_green_unmodified': 'RUN_original27.txt',
        'empty_revoked_amendment': 'test_empty_or_unaccepted_amendment_migration_refused, '
                                   'test_revoked_amendment_closes_new_route_only, test_inert_template_cannot_migrate',
        'caller_arbitrary_sku': 'test_caller_arbitrary_sku_and_original_sku_refused',
        'fake_catalog': 'test_fake_catalog_provenance_refused_by_production_reader',
        'snapshot_tamper': 'test_snapshot_tamper_and_stale_refused',
        'old_unresolved_new_hold': 'test_old_unresolved_holds_new_and_new_unresolved_holds_old',
        'all_in_global_negative': 'test_all_in_global_cap_negative_both_directions, '
                                  'test_exact_boundary_and_sql_trigger_cap_without_python',
        'two_real_os_processes': 'test_two_os_processes_old_and_new_route_cannot_exceed_100 (one OK, other REFUSED)',
        'migration_snapshot_proof': 'test_copy_migrate_preserves_authority_spent_remaining -> MIGRATION_COPY_PROOF.json',
    },
    'seam_label': 'All positives use fixture-provenance snapshots / fixture logic: SEAM results, NOT official market '
                  'business-tool success.',
    'archive5_constraints': 'MARKET_GENERATION_BRIEF_scope_restock_100a.md (S set, mandate, preintent path/schema, '
                            'single-dir unresolved scan, deadline anchor, gate anchor, checkout journal)',
    'readiness_today': 'real root: new SKUs HOLD generic_checkout_unregistered + price_registry_unregistered + '
                       'price_integration_scope (test_real_root_new_skus_are_honestly_held_today)',
    'stages': {
        'source_only_readiness': 'FIRST ENGINEERING CHECKPOINT ONLY; total deliverable incomplete',
        'official_decision_consumer': 'INERT: source-only seam; production new SKU cannot buy',
        'production_migration': 'PENDING parent approval (APPROVAL_TEMPLATE.json inert: accepted=false)',
        'official_generation': 'PENDING: market model via scope_launch_gated --run; engineering did not author the wrapper',
        'acceptance': 'PENDING parent',
        'runtime_integration_deployment': 'PENDING (candidate seams scope_routing + amendment_signer; production untouched)',
        'trade': 'NONE',
    },
    'parent_preserve': {'actor': '68156 proc_08c0df5a678d not stopped/restarted',
                        'tunnel': '51876 / public URL untouched',
                        'old_gate': 'FORGE_ONCE_1575716834458468373 untouched (tree digest asserted by gate tests)'},
    'pretrade_plan': [
        'fresh global_snapshot: spent/commitments/remaining; zero UNKNOWN in both routes; amendment not revoked',
        'fresh official catalog snapshot (own fetcher) + owned demand snapshot; market AI cites current customer obs '
        'ids and chooses exact SKU + resale (engineering never does)',
        'checkout_readiness empty (native generic checkout + price registry + price-integration scope) else HOLD',
        'authenticated inventory: no unit of that SKU held (per-SKU unsold <= 1); prior unit proven settled for rebuy',
        'fresh authenticated 402 quote, unit = 1, deadline <= now + 120, payee only from that quote',
        'actual elapsed >=1800s since last admission in either route, AND review slot unused',
        'quote_gate: positive net after ceil(1%)+210 fees, gas reserve and storage (inside total); no warranty, no loan, '
        'no below-cost',
        'all-in (value + gas_limit x max_fee) <= global remaining',
    ],
    'commit': 'not committed (brief: Do not commit)',
}
(S / 'ENGINEERING_RECEIPT.json').write_text(json.dumps(R, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print('written', len(R['staged_files']), 'staged files')
