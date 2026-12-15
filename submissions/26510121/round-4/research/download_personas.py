"""Download the complete public NVIDIA dataset, pinned and hash-checked.

Raw data remains local under ignored data/. No model API or credentials are used.
License/attribution: NVIDIA Corporation, Nemotron-Personas-Korea, CC BY 4.0.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
import sys

import requests

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SOURCES = ROOT / "sources"
REPO = "nvidia/Nemotron-Personas-Korea"
MARKET_SHA = "647a45e8312372e2839ecda92c1ff04fc4456a1c"


def get_json(url):
    r = requests.get(url, timeout=(15, 60))
    r.raise_for_status()
    return r.json()


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download_file(item, revision):
    target = DATA / Path(item["path"]).name
    expected = item.get("lfs", {}).get("oid")
    if target.exists() and target.stat().st_size == item["size"]:
        digest = sha256(target)
        if not expected or digest == expected:
            return dict(path=item["path"], size=item["size"], sha256=digest, reused=True)
    url = f"https://huggingface.co/datasets/{REPO}/resolve/{revision}/{item['path']}?download=true"
    partial = target.with_suffix(".part")
    for attempt in range(4):
        try:
            with requests.get(url, stream=True, timeout=(20, 90)) as response:
                response.raise_for_status()
                with partial.open("wb") as f:
                    for chunk in response.iter_content(4 * 1024 * 1024):
                        if chunk:
                            f.write(chunk)
            if partial.stat().st_size != item["size"]:
                raise ValueError(f"size mismatch: {item['path']}")
            digest = sha256(partial)
            if expected and digest != expected:
                raise ValueError(f"sha256 mismatch: {item['path']}")
            partial.replace(target)
            return dict(path=item["path"], size=item["size"], sha256=digest, reused=False)
        except (requests.RequestException, ValueError):
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    SOURCES.mkdir(exist_ok=True)
    meta = get_json(f"https://huggingface.co/api/datasets/{REPO}")
    revision = meta["sha"]
    tree = get_json(f"https://huggingface.co/api/datasets/{REPO}/tree/{revision}?recursive=true&expand=false")
    shards = [x for x in tree if x["path"].endswith(".parquet")]
    print(f"revision={revision}; shards={len(shards)}; bytes={sum(x['size'] for x in shards)}", flush=True)
    result = {"dataset": REPO, "revision": revision, "license": "CC BY 4.0", "attribution": "NVIDIA Corporation",
              "retrieved_at": datetime.now(timezone.utc).isoformat(), "tree": shards, "files": [],
              "market_revision": MARKET_SHA, "public_sources": {}}
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(download_file, x, revision) for x in shards]
        for fut in as_completed(futures):
            item = fut.result()
            result["files"].append(item)
            print(f"downloaded {len(result['files'])}/{len(shards)} {item['path']} sha256={item['sha256'][:12]}", flush=True)
            (SOURCES / "download_manifest.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    urls = {
        "dataset_card.md": f"https://huggingface.co/datasets/{REPO}/raw/{revision}/README.md",
        "persona-pool.py": f"https://raw.githubusercontent.com/Q00/agent-market/{MARKET_SHA}/deploy/persona-pool.py",
        "customer.py": f"https://raw.githubusercontent.com/Q00/agent-market/{MARKET_SHA}/house/customer.py",
        "ROUND4.md": f"https://raw.githubusercontent.com/Q00/agent-market/{MARKET_SHA}/market/ROUND4.md",
        "entities.py": f"https://raw.githubusercontent.com/Q00/agent-market/{MARKET_SHA}/market/entities.py",
    }
    for name, url in urls.items():
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        (SOURCES / name).write_bytes(r.content)
        result["public_sources"][name] = {"url": url, "sha256": hashlib.sha256(r.content).hexdigest()}
    try:
        url = "https://market.ourolabs.ai/api/catalog"
        r = requests.get(url, timeout=20)
        r.raise_for_status()
        catalog = r.json()
        if not isinstance(catalog, (dict, list)) or not catalog:
            raise ValueError("empty/non-catalog payload")
        (DATA / "market_catalog.json").write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
        result["catalog"] = {"source": url, "retrieved_at": datetime.now(timezone.utc).isoformat(), "live": True}
    except (requests.RequestException, ValueError) as e:
        previous = ROOT.parents[1] / "week-08" / ".market" / "catalog.json"
        if not previous.exists():
            raise
        (DATA / "market_catalog.json").write_bytes(previous.read_bytes())
        result["catalog"] = {"source": "local Round 3 catalog snapshot", "live": False,
                             "error": f"{type(e).__name__}: {str(e)[:250]}"}
    result["complete"] = len(result["files"]) == len(shards)
    (SOURCES / "download_manifest.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("complete; catalog=" + json.dumps(result["catalog"], ensure_ascii=True), flush=True)


def snapshot_market():
    """Public GETs only; retain the round so pre-opening data is not mistaken for Round 4."""
    DATA.mkdir(parents=True, exist_ok=True)
    results = {"retrieved_at": datetime.now(timezone.utc).isoformat(), "endpoints": {}}
    for endpoint in ("stats", "agents", "shops", "chain", "restock"):
        url = f"https://market.ourolabs.ai/api/{endpoint}"
        try:
            response = requests.get(url, timeout=(10, 20))
            response.raise_for_status()
            body = response.json()
            path = DATA / f"public_{endpoint}.json"
            path.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
            summary = {"url": url, "status": response.status_code, "sha256": sha256(path)}
            if isinstance(body, dict):
                summary["round"] = body.get("round")
                for key in ("agents", "shops"):
                    if isinstance(body.get(key), list):
                        summary[key + "_count"] = len(body[key])
                if endpoint == "stats":
                    summary["round_counts"] = {
                        str(k): {name: v.get(name) for name in ("results", "deals", "walkaways")}
                        for k, v in (body.get("rounds") or {}).items() if isinstance(v, dict)}
            results["endpoints"][endpoint] = summary
        except (requests.RequestException, ValueError) as e:
            results["endpoints"][endpoint] = {"url": url, "error": f"{type(e).__name__}: {str(e)[:250]}"}
        print(endpoint + " " + json.dumps(results["endpoints"][endpoint], ensure_ascii=True), flush=True)
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "public_market_snapshot_manifest.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    snapshot_market() if "--market-snapshot" in sys.argv else main()
