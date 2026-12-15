"""Parent-only: fixed GET /api/owned-decision/inventory via the existing batch_cli._rpc (app key as cookie, never
printed). Prints a summary only: unit / sku / grade / expires_at / cert_present. No raw response is saved."""
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
import batch_cli  # noqa: E402


def summary(status, out):
    if status != 200 or not isinstance(out, dict) or out.get('ok') is not True:
        return [f'inventory unavailable: http={status} error={(out or {}).get("error")}']
    lines = [f'inventory: {out.get("unit_count")} units (round {out.get("round")})']
    for u in out.get('units') or []:
        lines.append(f'  unit={u.get("unit")} sku={u.get("sku")} grade={u.get("grade")} '
                     f'expires_at={u.get("expires_at")} cert_present={bool(u.get("cert_present"))}')
    return lines


def main():
    status, out = batch_cli._rpc('GET', 'inventory')
    print('\n'.join(summary(status, out)))
    return 0 if status == 200 else 1


if __name__ == '__main__':
    sys.exit(main())
