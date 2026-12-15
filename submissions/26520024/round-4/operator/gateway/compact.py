"""Cutting raw tool results down in code, before any model reads them: no model call, nothing invented.

- the same tool with the same args keeps only its newest result,
- JSON results are parsed and re-dumped compactly, with long lists and long strings cut (the cut is marked),
- every entry has a size cap.
"""
import json

LIST_KEEP = 12
STR_KEEP = 240
ENTRY_CHARS = 1500


def shrink(v, depth=0):
    if isinstance(v, dict):
        return {k: shrink(x, depth + 1) for k, x in list(v.items())[:40]}
    if isinstance(v, list):
        out = [shrink(x, depth + 1) for x in v[:LIST_KEEP]]
        if len(v) > LIST_KEEP:
            out.append(f"... {len(v) - LIST_KEEP} more")
        return out
    if isinstance(v, str) and len(v) > STR_KEEP:
        return v[:STR_KEEP] + "..."
    return v


def parse_json(text):
    """The JSON value at the start of the text (after optional prose), or None."""
    text = (text or "").strip()
    for i, ch in enumerate(text):
        if ch in "{[":
            try:
                return json.JSONDecoder().raw_decode(text, i)[0]
            except ValueError:
                return None
    return None


def compact_observation(obs):
    v = parse_json(obs)
    out = json.dumps(shrink(v), ensure_ascii=False, separators=(",", ":")) if v is not None else " ".join(str(obs).split())
    return out[:ENTRY_CHARS] + ("..." if len(out) > ENTRY_CHARS else "")


def compact_entries(entries):
    """Journal entries {tool, args, observation, ts} -> the same, deduplicated and compacted, oldest first."""
    newest = {}
    for e in entries:
        key = (e.get("tool"), json.dumps(e.get("args") or {}, sort_keys=True, ensure_ascii=False))
        newest[key] = e
    out = []
    for e in sorted(newest.values(), key=lambda e: e.get("ts", 0)):
        args = {k: (v[:120] + "...") if isinstance(v, str) and len(v) > 120 else v for k, v in (e.get("args") or {}).items()
                if k not in ("logic", "test")}
        out.append({"ts": e.get("ts"), "tool": e.get("tool"), "args": args,
                    "result": compact_observation(e.get("observation"))})
    return out


def recent_steps(messages, n=4, chars=800):
    """The last n moves of the run with what came back, cut short: enough for a consult to know where things are."""
    steps = []
    for i, m in enumerate(messages):
        if m.get("role") == "assistant":
            obs = next((x.get("content") for x in messages[i + 1:i + 2] if x.get("role") == "user"), "")
            mv = parse_json(str(m.get("content"))) or {}
            steps.append({"action": mv.get("action") if isinstance(mv, dict) else None,
                          "args": shrink((mv.get("args") if isinstance(mv, dict) else None) or {}),
                          "result": compact_observation(str(obs).removeprefix("Observation: "))[:chars]})
    return steps[-n:]
