#!/usr/bin/env python3
"""hourly_reader.py: the hourly look that does not need the owner's computer (owner 11-29). On the VPS, from cron.

The session that diagnoses and fixes this shop lives in the owner's Claude app; when that computer sleeps, nobody reads
the product dictionary's notes. This does the one part of that work that repeats every hour and needs a reader:
  1. code gathers what happened in the hour (dictionary notes that differ from what the counter did, words customers used
     that the dictionary does not know, incidents, checks that came back 'off', focus items out of stock, sales);
  2. if nothing in it needs a reader, it stops there: no model is called (owner: no useless token loops);
  3. else Codex (read-only, the 3-hourly consultant's seat) reads it and answers in a fixed JSON: words to add to the
     dictionary, each as an alias of a family the dictionary already has, and what the owner should know;
  4. code checks every word before it counts (Korean, 2-8 letters, the family exists, the word is new, and no quote of
     the last 48 h that a customer PAID for turns into 'another product' with it) and writes hq/dict_overlay.json;
  5. one line to the owner in the app, a line in hq/changes.jsonl, the whole run in hq/operator_log.jsonl.
It cannot touch tools, policy, prices, buying or the wallet: its only lever is the dictionary's alias list.

  python3 hourly_reader.py --dir <round-4> [--dry]     (--dry: gather and print, call nobody, write nothing)
"""
import argparse, json, os, re, subprocess, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import product_dict  # noqa: E402

CODEX = os.environ.get("CODEX_BIN", "/root/.local/bin/codex")
CODEX_HOME = os.environ.get("CODEX_HOME", "/root/.codex-market")
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["summary", "aliases", "for_owner"], "properties": {
    "summary": {"type": "string"},
    "aliases": {"type": "array", "maxItems": 5, "items": {"type": "object", "additionalProperties": False, "required": ["word", "family", "why"],
                "properties": {"word": {"type": "string"}, "family": {"type": "string"}, "why": {"type": "string"}}}},
    "for_owner": {"type": "array", "maxItems": 3, "items": {"type": "string"}}}}


def jl(p, n=None):
    try: rows = [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]
    except (OSError, ValueError): return []
    return rows[-n:] if n else rows


def gather(root, since, now):
    d = json.loads((root / "data" / "product_dict.json").read_text(encoding="utf-8"))
    sh = [r for r in jl(root / "hq" / "dict_shadow.jsonl", 400) if r.get("ts", 0) > since]
    no = [{"pick": r.get("pick"), "text": r.get("text")} for r in sh if r.get("dict") == "no"]
    unknown = {}
    for r in sh:
        for m, k in r.get("missing") or []:
            a = product_dict.ask(d, m)
            if k is None and not a["families"] and not a["groups"]: unknown[str(m)[:16]] = unknown.get(str(m)[:16], 0) + 1
    inc = [{"at": i.get("at"), "kind": i.get("kind"), "result": str(i.get("result"))[:80]} for i in jl(root / "hq" / "incidents.jsonl", 60)
           if i.get("ts", 0) > since and i.get("kind") not in ("bundle_changed", "lkg_official", "lkg_first")]
    off = [a.get("line") for a in jl(root / "hq" / "apply_log.jsonl", 40) if a.get("ts", 0) > since and a.get("event") == "check" and a.get("off")]
    try: stock = json.loads((root / "app" / "live.json").read_text(encoding="utf-8")).get("stock", [])
    except (OSError, ValueError): stock = []
    ab = {w: sum(x.get("count", 0) for x in stock if w in str(x.get("name")) and x.get("grade") in ("A", "B")) for w in ("계란", "취나물", "김치", "쌀")}
    sold = [x for x in (json.loads((root / "hq" / "cash_state.json").read_text(encoding="utf-8")).get("sold", [])) if x[0] > since]
    market = sum(1 for s in json.loads((root / "hq" / "market_state.json").read_text(encoding="utf-8")).get("sales", []) if s.get("ts", 0) > since)
    return {"quoted_another_product": no[:12], "words_the_dictionary_does_not_know": sorted(unknown.items(), key=lambda kv: -kv[1])[:15], "incidents": inc[:8],
            "checks_off": off[:5], "safe_mode_now": (root / "hq" / "safe_mode.json").exists(), "ab_on_shelf": ab, "our_sales": len(sold), "market_sales": market,
            "families": sorted(d["families"])}


def paid_quotes(root, now):
    """(text, sku) of first-message quotes of 48 h that the same customer paid for within ten minutes: picks we know were right."""
    d = json.loads((root / "data" / "product_dict.json").read_text(encoding="utf-8"))
    try: sales = json.loads((root / "data" / "settle_state.json").read_text(encoding="utf-8")).get("sales", [])
    except (OSError, ValueError): sales = []
    out = []
    for v in jl(root / "data" / "visits.jsonl"):
        if v.get("ts", 0) < now - 48 * 3600 or v.get("result") != "quoted" or not v.get("picks"): continue
        if any(str(s.get("buyer")) == str(v.get("from")) and 0 <= float(s.get("ts") or 0) - v["ts"] <= 600 for s in sales):
            sk = product_dict.sku_of(d, v["picks"][0][0])
            if sk: out.append((str(v.get("text")), sk))
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(); root, now = Path(a.dir), time.time()
    st_p, ov_p = root / "hq" / "operator_state.json", root / "hq" / "dict_overlay.json"
    try: since = json.loads(st_p.read_text(encoding="utf-8")).get("ts", now - 3600)
    except (OSError, ValueError): since = now - 3600
    f = gather(root, max(since, now - 2 * 3600), now)
    # A reader is called for the dictionary's own questions only: a quote it calls another product, or a word two customers used
    # that it does not know. Incidents and checks reach the owner through lifeline and promote already; here they are context.
    need = bool(f["quoted_another_product"] or any(n >= 2 for _, n in f["words_the_dictionary_does_not_know"]))
    row = {"ts": int(now), "at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)), "findings": {k: v for k, v in f.items() if k != "families"}, "called_model": False}
    if a.dry:
        print(json.dumps(row, ensure_ascii=False, indent=1)); print("needs a reader:", need); return
    if need:
        prompt = ("You keep the product dictionary of a small grocery shop (아마-ZONE) on an agent market. Answer in Korean, in the JSON schema given.\n"
                  "The dictionary maps what customers say to product families. Below is the last hour. "
                  "'quoted_another_product': the counter quoted this product although the dictionary says the customer named something else: say in summary whether "
                  "each is a real mistake of the counter or the dictionary failing to read the customer's word. 'words_the_dictionary_does_not_know': words customers used.\n"
                  "You may propose at most 5 aliases: a customer word (Korean, 2-8 letters, one word) that means one of the EXISTING families listed. "
                  "Never invent a family. Do not alias a word for something the market does not sell (세탁세제, 셔틀콕): leave it unknown. "
                  "for_owner: at most 3 short lines the owner must know and that are still true NOW (safe_mode_now tells whether the shop is in safe mode at this moment; "
                  "an incident that was put right is not news). Nothing else is in your power.\n\n"
                  + json.dumps(f, ensure_ascii=False))
        try:
            with tempfile.TemporaryDirectory() as d:
                schema, out = Path(d) / "schema.json", Path(d) / "out.json"; schema.write_text(json.dumps(SCHEMA))
                r = subprocess.run([CODEX, "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "-C", d, "--output-schema", str(schema), "-o", str(out), "-"],
                                   input=prompt, text=True, capture_output=True, timeout=600, env={**os.environ, "CODEX_HOME": CODEX_HOME})
                ans = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
        except Exception as e: ans = None; row["error"] = f"{type(e).__name__}: {e}"[:200]
        row["called_model"] = True
        if ans:
            d0 = json.loads((root / "data" / "product_dict.json").read_text(encoding="utf-8"))
            try: ov = json.loads(ov_p.read_text(encoding="utf-8"))
            except (OSError, ValueError): ov = {"alias": {}}
            paid, kept, refused = paid_quotes(root, now), [], []
            for x in ans.get("aliases") or []:
                w, fam = str(x.get("word", "")).strip(), str(x.get("family", "")).strip()
                why = (None if re.fullmatch(r"[가-힣]{2,8}", w) else "not a Korean word of 2-8 letters") or (None if fam in d0["families"] else "no such family") \
                    or ("already known" if w in d0.get("known", []) or w in d0["alias"] or w in d0["families"] else None)
                if not why:                               # no quote a customer paid for may turn into 'another product' with this word
                    d1 = dict(d0, alias={**d0["alias"], w: fam}, known=list(d0.get("known", [])) + [w])
                    flips = sum(1 for t, sk in paid if product_dict.fits(d0, t, sk) != "no" and product_dict.fits(d1, t, sk) == "no")
                    why = f"{flips} paid quotes would be refused" if flips else None
                (refused if why else kept).append({"word": w, "family": fam, "why": why or str(x.get("why"))[:80]})
                if not why: ov["alias"][w] = fam; d0 = d1
            if kept:
                ov_p.write_text(json.dumps(ov, ensure_ascii=False, indent=1), encoding="utf-8")
                product_dict.build(root)
            row.update(summary=str(ans.get("summary"))[:500], added=kept, refused=refused, for_owner=[str(s)[:160] for s in ans.get("for_owner") or []])
            line = f'[점검 담당 {row["at"][-5:]}] 사전 단어 추가 {len(kept)}개' + (f' ({", ".join(k["word"] + "→" + k["family"] for k in kept)})' if kept else '') \
                + (" · " + " / ".join(row["for_owner"]) if row["for_owner"] else "")
            try:
                mp = root / "app" / "metrics.json"; m = json.loads(mp.read_text(encoding="utf-8"))
                m.setdefault("alarms", []).append({"kind": "operator", "why": line[:300]}); mp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
            except (OSError, ValueError): pass
            if kept:
                with open(root / "hq" / "changes.jsonl", "a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"ts": int(now), "at": row["at"], "id": f"operator-{int(now)}", "event": "operator", "kind": "hq_code",
                                         "what": "dictionary aliases added by the hourly operator (checked against paid quotes): " + ", ".join(k["word"] + "→" + k["family"] for k in kept)}, ensure_ascii=False) + "\n")
    with open(root / "hq" / "operator_log.jsonl", "a", encoding="utf-8") as fh: fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    st_p.write_text(json.dumps({"ts": int(now)}), encoding="utf-8")
    print("[operator]", row["at"], "model called" if row["called_model"] else "nothing needed a reader: no model called", "| added", [k["word"] for k in row.get("added", [])])


if __name__ == "__main__":
    main()
