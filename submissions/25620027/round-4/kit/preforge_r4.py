# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Run official ReAct forge steps with test execution isolated from the network.

Stdin/stdout carries model requests. The supervising process owns the provider key.
The market URL sets the target permission only. This program never starts kit run.
"""

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import sys
import time


sys.path.insert(0, "/opt/r4/kit")
import agent_kit
from opening_prompt import install


MARKET = "https://market.ourolabs.ai"
HOST = "market.ourolabs.ai"
PREFIX = "R4_MODEL_REQUEST "
RESULT = "R4_PREFORGE_RESULT "


class StageReported(Exception):
    """End an offline turn after the official forge outcome is recorded."""


class ModelStopped(Exception):
    """The metered relay can no longer make requests within its ceiling."""


def records(file):
    return [json.loads(line) for line in file.read_text().splitlines() if line.strip()] if file.is_file() else []


def model_complete(_model, messages, max_tokens=4000, timeout=180):
    if len(messages) != 2 or not messages[1]["content"].startswith("Owner request "):
        raise StageReported
    print(PREFIX + json.dumps({"messages": messages, "max_completion_tokens": max_tokens}, ensure_ascii=False), flush=True)
    response = json.loads(sys.stdin.readline())
    if response.get("stop"):
        raise ModelStopped
    return str(response.get("content") or "")


def manifest(root, toolbox):
    return {name: {"version": item["version"], "logic": agent_kit.sha(root/"tools"/name/"logic.py"),
                   "record": agent_kit.sha(root/"tools"/name/"forge.json")}
            for name,item in sorted(toolbox.tools.items())}


def run(root, specs, orderfile, count, require_empty, skip, approved, allow_partial, checkpoint=None):
    if {name for _,name in socket.if_nameindex()} != {"lo"}:
        raise SystemExit("preforge requires Docker --network none")
    order = json.loads(orderfile.read_bytes())
    for step in order.values():
        step.pop("after",None)
    if require_empty and any(root.iterdir()):
        raise SystemExit("preforge requires the newly created empty R4 volume")
    os.chdir(root)
    (root/"logs").mkdir(exist_ok=True)
    # Addresses and signing keys are disposable fixtures in /tmp, never the live kit wallets.
    keys = {role: agent_kit.maroo.Wallet.load(Path("/tmp")/f"preforge-{role}.key") for role in ("shop","buyer")}
    signer = agent_kit.Signer(keys, root)
    try:
        ctx = {"market": MARKET, "name": "SUNGJINHO", "tokens": {role:"offline-fixture-only" for role in keys},
               "addresses": {role:key.address for role,key in keys.items()}, "signer": signer}
        agent = json.loads(Path("/opt/r4/seed/agent.json.example").read_bytes())
        agent["llm"] = {"base":"http://127.0.0.1:1/v1","model":"gpt-6.2-sol"}
        agent["max_steps"] = 3   # A bounded official read_tool → forge sequence.
        toolbox = agent_kit.Toolbox(root,ctx)
        prior = {}
        stages = list(order.items())
        for spec,step in stages[:skip]:
            if spec in approved:
                name = step["tool"]
                prior[name] = prior.get(name,0)+1
        if checkpoint is not None:
            saved = json.loads(checkpoint.read_bytes())
            if manifest(root, toolbox) != saved:
                raise SystemExit("preforge checkpoint hashes differ from the running volume")
        elif {n:t["version"] for n,t in toolbox.tools.items()} != prior:
            raise SystemExit("preforge checkpoint does not match the approved prefix")
        mind = agent_kit.Mind(root,agent,agent_kit.Model(agent),toolbox,ctx,list(keys))
        original_forge = toolbox.forge
        expected = None

        def scoped_forge(args):
            perm = args.get("permission") or {}
            current = toolbox.tools.get(expected["tool"])
            exact = expected.get("permission")
            if current and expected.get("preserve_permission",True):
                exact = current["perm"]
            declared = {k:v for k,v in perm.items() if v not in (None,[],"")}
            if exact is not None:
                allowed = {k:v for k,v in exact.items() if v not in (None,[],"")}
                allowed = {**allowed,"network":[HOST if x == "MARKET_HOST" else x for x in allowed.get("network",[])]}
                allowed = {k:v for k,v in allowed.items() if v not in (None,[],"")}
                if declared != allowed:
                    return {"test":"failed","error":"permission differs from the approved contract"}
            if args.get("name")!=expected["tool"] or set(perm.get("network") or [])-{HOST} or perm.get("exec"):
                return {"test":"failed","error":"this stage permits only its tool and the exact market host"}
            required_functions = expected.get("function_hashes", {})
            if required_functions:
                try:
                    tree = ast.parse(args.get("logic") or "")
                    actual = {n.name: hashlib.sha256(ast.dump(n).encode()).hexdigest()
                              for n in tree.body if isinstance(n, ast.FunctionDef)}
                except (SyntaxError, TypeError, ValueError):
                    actual = {}
                missing = [name for name,digest in required_functions.items() if actual.get(name) != digest]
                if missing:
                    return {"test": "failed", "error": "approved function changed: " + ", ".join(missing)}
            if expected.get("require_functional_sale"):
                logic = args.get("logic") or ""
                if not isinstance(logic,str) or "checkout disabled" in logic.lower():
                    return {"test":"failed","error":"normal sale must reach a signing function"}
                if expected["tool"] == "shop_fulfill":
                    essential = {"id","shop","shop_url","item","iat","cert","claim","currency","warranty_hours"}
                    if not essential <= set(re.findall(r"[a-z_]+",logic)):
                        return {"test":"failed","error":"official checkout fields missing"}
            return original_forge(args)

        toolbox.forge = scoped_forge
        original_parse = agent_kit.parse
        def safe_move(raw):
            move = original_parse(raw)
            if move and move["action"]=="forge_tool":
                return move
            if move and move["action"]=="read_tool" and move.get("args",{}).get("name") in [expected["tool"], *expected.get("depends",[])]:
                return move
            return None
        agent_kit.parse = safe_move
        agent_kit.Model.complete = model_complete
        install(agent_kit,specs,order)
        outcomes = []
        stop = False
        for spec,expected in stages[skip:count]:
            name = expected["tool"]
            started = time.monotonic()
            stage = {"spec":spec,"tool":name,"attempts":[]}
            missing = [dep for dep in expected.get("depends", []) if dep not in toolbox.tools]
            if missing:
                stage.update(passed=False, seconds=0, missing_dependencies=missing)
                outcomes.append(stage)
                print(RESULT+json.dumps({"stage":stage},ensure_ascii=False),flush=True)
                if not allow_partial:
                    return 2
                continue
            previous = toolbox.tools.get(name,{}).get("version",0)
            max_attempts = expected.get("max_attempts", 3)
            if type(max_attempts) is not int or not 1 <= max_attempts <= 3:
                raise SystemExit("invalid scoped forge attempt limit")
            for i in range(max_attempts):
                events = agent_kit.Event("human","R4 offline owner",f"[[r4-open:{spec}]] {name} 공식 forge 및 오프라인 시험.")
                if i:
                    events.text += " 직전 시험이 통과하지 못했습니다. " + str(stage["attempts"][-1]["error"])[:260]
                offset = len(records(root/"logs/react.jsonl"))
                before = len(records(root/"logs/forge.jsonl"))
                try:
                    mind.run_once([events])
                except StageReported:
                    pass
                except ModelStopped:
                    stop = True
                mind.pending.clear()
                actions = records(root/"logs/react.jsonl")[offset:]
                forged = records(root/"logs/forge.jsonl")[before:]
                passed = toolbox.tools.get(name,{}).get("version",0)>previous and any(r.get("passed") for r in forged)
                if stop:
                    note = "OpenAI reservation limit"
                elif passed:
                    note = None
                elif actions and actions[-1].get("action")=="read_tool":
                    note = "model requested read_tool but never submitted a forge action"
                else:
                    note = actions[-1].get("observation","invalid model action")[:300] if actions else "invalid model action"
                stage["attempts"].append({"pass":passed,"forge_logs":len(forged),"react_logs":len(actions),"error":note})
                if passed or stop:
                    break
            stage.update(passed=passed,seconds=round(time.monotonic()-started,2))
            outcomes.append(stage)
            print(RESULT+json.dumps({"stage":stage},ensure_ascii=False),flush=True)
            if not passed and not allow_partial:
                return 2
            if stop:
                break
        verified = agent_kit.Toolbox(root,ctx)
        snapshot = manifest(root,toolbox)
        if snapshot != manifest(root,verified):
            raise SystemExit("the official loader did not reload the identical records")
        attempted = skip+len(outcomes)
        deferred = [s["spec"] for s in outcomes if not s["passed"]]
        deferred.extend(spec for spec,_ in stages[attempted:count])
        print(RESULT+json.dumps({"tools":snapshot,"stages":attempted,"network":"none",
                                 "deferred_new":deferred,"budget_stopped":stop}),flush=True)
    finally:
        signer.http.shutdown()
        signer.http.server_close()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,required=True)
    parser.add_argument("--specs",type=Path,required=True)
    parser.add_argument("--order",type=Path,required=True)
    parser.add_argument("--count",type=int)
    parser.add_argument("--skip",type=int,default=0)
    parser.add_argument("--approved",default="")
    parser.add_argument("--allow-partial",action="store_true")
    parser.add_argument("--require-empty",action="store_true")
    parser.add_argument("--checkpoint", type=Path)
    args=parser.parse_args()
    raise SystemExit(run(args.root,args.specs,args.order,args.count,args.require_empty,args.skip,
                         set(filter(None,args.approved.split(','))),args.allow_partial,args.checkpoint))
