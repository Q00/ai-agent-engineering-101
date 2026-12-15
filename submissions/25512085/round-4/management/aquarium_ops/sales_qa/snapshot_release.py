"""Owner-requested permission-only sales release. No changes to logic, tests or the QA corpus."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

BASE = "e4e5612cc81ec1a883b6a50e9cc22eafe45020c6a6419cff9238878387e04947"
SHOP = "app/market-control/shop_inventory_snapshot.json"
SALES = "app/market-control/sales_inventory_snapshot.json"


def build(src):
    import tool_versions as tv
    from forge_runner import parse_permission
    if src.name != "sales_handler" or src.version != 90 or src.bundle_sha != BASE or src.pinned:
        raise ValueError("unexpected sales source")
    before = src.files[0]
    if before.count(SHOP.encode()) != 2 or SALES.encode() in before:
        raise ValueError("unexpected write list")
    after = (before.replace(SHOP.encode(), SALES.encode())
             .replace(b"version: 90", b"version: 91")
             .replace(b"replaces: sales_handler@89", b"replaces: sales_handler@90"))
    meta = parse_permission(before.decode())
    write = meta["permission"]["write"]
    for suffix in ("", ".tmp"):
        write[write.index(SHOP + suffix)] = SALES + suffix
    meta.update(version=91, replaces="sales_handler@90")
    if parse_permission(after.decode()) != meta:
        raise ValueError("unexpected permission delta")
    payload = dict(src.as_bytes(), **{"permission.yml":after})
    checks = {k:tv.digest(v) for k,v in payload.items()}
    item = dict(name=src.name, version=91, sha256=checks)
    bundle = tv.digest(tv.canonical(item))
    return tv.Snapshot(src.name, 91, src.sha, bundle, tuple(payload[k] for k in tv.FILES), True)


def stage(tools, candidate):
    import tool_versions as tv
    folder = tools / ".versions" / candidate.name / candidate.bundle_sha
    files = candidate.as_bytes()
    files["forge.json"] = tv.canonical(dict(tool=candidate.name, version=candidate.version,
        base_version=90, base_bundle=BASE, kit="operator-snapshot-paths",
        sha256={name:tv.digest(raw) for name,raw in files.items()}))
    if folder.resolve() != folder:
        raise ValueError("unexpected version directory")
    if not folder.exists():
        folder.mkdir(parents=True, exist_ok=False)
        for name, raw in files.items():
            with (folder / name).open("xb") as stream:
                stream.write(raw)
    if set(folder.iterdir()) != {folder/name for name in files} or any(
            (folder/name).resolve() != folder/name or (folder/name).read_bytes() != raw
            for name,raw in files.items()):
        raise ValueError("bundle already exists with different contents")
    return tv.canonical(dict(schema=1, version=91, name=candidate.name, bundle_sha=candidate.bundle_sha))


def guarded_fixture(kit, snap):
    """Run only the real snapshot method in a disposable project with the real file guard."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / SALES).parent.mkdir(parents=True)
        (root / "logs").mkdir()
        (root / SHOP).write_bytes(b"unchanged")
        for name,raw in snap.as_bytes().items():
            (root / name).write_bytes(raw)
        child = """
import sys,time,json
from pathlib import Path
sys.path[:0] = [sys.argv[1],str(Path.cwd())]
import forge_runner as runner
import logic
permission = runner.parse_permission(Path('permission.yml').read_text(encoding='utf-8'))['permission']
runner.guard(permission, Path.cwd(), None)
units = [dict(sku='G12345678',unit='fixture',name='fixture',kind='food',grade='B',
              cost=3000,list_price=10000,hours_left=95)]
logic._snapshot_sales_inventory(units,int(time.time()))
"""
        res = subprocess.run([sys.executable, "-B", "-I", "-X", "utf8", "-c", child, str(kit)],
                             cwd=root, capture_output=True, timeout=15)
        if res.returncode:
            raise RuntimeError("snapshot fixture failed: " + res.stderr.decode("utf8","replace").splitlines()[-1][:160])
        err = root / "logs/sales_inventory_snapshot.log"
        assert (root/SHOP).read_bytes() == b"unchanged"
        assert not (root/(SALES+".tmp")).exists()
        if snap.version == 90:
            assert not (root/SALES).exists() and "PermissionError" in err.read_text()
        else:
            assert json.loads((root/SALES).read_bytes())["total_units"] == 1 and not err.exists()
