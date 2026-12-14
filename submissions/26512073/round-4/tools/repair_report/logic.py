from pathlib import Path

def run(args, kit):
    report = '\n2026-11-25 repair-only report: issue_checkout remains v4; no replacement candidate was forged. Source inspection confirmed that v4 overwrites holds.json on issuance and treats the caller near_expiry_verified flag as sufficient loss evidence. Its own test uses a fake JWT and does not establish cryptographic compatibility. Independent review reported that v4 can sign valid checkout tokens with an ephemeral signer, but the two defects remain. repair_inspect v1 was forged and its own sandbox test passed; it was not called live under repair-only restrictions. Deprecated checkout versions, current clearing and inventory cards, the independent checkout contract checks, shared state integration, and loss-boundary and settlement acceptance tests remain to be inspected or completed. No independent acceptance checks were run. reconcile_holds remains v2 and is not integrated with issuance. No real kimchi or egg reconciliation or milk settlement verification was performed. No stock was bought, advertised, settled, refunded, or paid; no live holds were changed. Do not resume trading or claim recovery.\n'
    with Path('notes.md').open('a', encoding='utf-8') as f:
        f.write(report)
    return {'recorded': True}
