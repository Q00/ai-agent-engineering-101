"""Commit the agent's logs once a day (owner's rule from 12/01: logs/ are committed daily for the submission).
Every day at 23:55 KST, until <end epoch>: git add logs/forge.jsonl, logs/react.jsonl, logs/agent-kit.log and commit if
they changed. Commits only these three paths and touches nothing else. After a successful commit it runs
git push origin week-12 (owner's OK, 12/01); a failed push is written to the report line. Appends one line per run to
reports/daily_logs_commit.md.
usage: python analysis/daily_logs_commit.py <round-4 dir> <end epoch>"""
import subprocess, sys, time
from pathlib import Path

R, END = Path(sys.argv[1]).resolve(), float(sys.argv[2])
FILES = ['logs/forge.jsonl', 'logs/react.jsonl', 'logs/agent-kit.log']
MSG = 'week-12: daily logs {d} (forge.jsonl, react.jsonl, agent-kit.log)\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>'


def git(*a):
    return subprocess.run(['git', *a], cwd=R, capture_output=True, text=True, encoding='utf-8', errors='replace')


def next_run(now):
    t = time.localtime(now)
    at = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 23, 55, 0, 0, 0, -1))
    return at if at > now else at + 86400


while True:
    at = next_run(time.time())
    if at > END:
        break
    while time.time() < at:
        time.sleep(min(60, at - time.time()))
    day = time.strftime('%m/%d')
    git('add', '--', *FILES)
    staged = git('diff', '--cached', '--name-only', '--', *FILES).stdout.split()
    if staged:
        r = git('commit', '-m', MSG.format(d=day), '--', *FILES)
        if r.returncode == 0:
            res = git('log', '-1', '--format=%h').stdout.strip()
            p = git('push', 'origin', 'week-12')
            res += ' pushed' if p.returncode == 0 else ' PUSH FAILED ' + (p.stderr or p.stdout).strip()[:200]
        else:
            res = 'FAILED ' + (r.stderr or r.stdout).strip()[:200]
    else:
        res = 'no change'
    with open(R / 'reports' / 'daily_logs_commit.md', 'a', encoding='utf-8') as g:
        g.write(f"- {time.strftime('%m/%d %H:%M')} {res} ({len(staged)} files)\n")
    print(day, res, flush=True)
