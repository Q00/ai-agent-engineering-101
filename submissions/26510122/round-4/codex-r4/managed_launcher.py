"""Launch the immutable official kit under the Round 4 execution boundary."""
import argparse
import hashlib
import json
import os
import stat
from pathlib import Path
import sys

import httpx

from worker_bootstrap import market_class, registered_party
from dispatcher import Unavailable


SHOP = "outseop-r4"
MARKET = "https://market.ourolabs.ai"


def verify_kit(operator):
    metadata = json.loads((operator / "sources/upstream.json").read_text(encoding="utf-8"))
    expected = {entry["name"]: entry["upstream_git_blob_sha"] for entry in metadata["files"]}
    if len(expected) != 7:
        raise RuntimeError("official kit manifest must contain seven inputs")
    for name, sha in expected.items():
        item = (operator / "kit" / name).read_bytes()
        digest = hashlib.sha1(b"blob " + str(len(item)).encode() + b"\0" + item).hexdigest()
        if digest != sha:
            raise RuntimeError("official kit integrity mismatch: " + name)


def install(official, *, enable_stock=False, stock_lines=10, native_factory=None, public_options=None, catalogue_options=None,forum_operator=None,catalogue_managed=None):
    from managed_runtime import managed_classes
    if catalogue_options is not None:
        import broker_public_catalogue_host_candidate as catalogue_broker
        if catalogue_managed is None:
            import managed_runtime_public_catalogue_host_candidate as catalogue_managed
        catalogue_managed.Broker = catalogue_broker.Broker
        toolbox, mind, app = catalogue_managed.managed_classes(
            official,enable_stock=enable_stock,stock_lines=stock_lines,**catalogue_options)
    elif public_options is not None:
        import broker_public_response_host_candidate as public_broker
        import managed_runtime_public_response_host_candidate as public_managed
        public_managed.Broker = public_broker.Broker
        toolbox, mind, app = public_managed.managed_classes(
            official,enable_stock=enable_stock,stock_lines=stock_lines,**public_options)
    elif native_factory is None:
        toolbox, mind, app = managed_classes(official,enable_stock=enable_stock,stock_lines=stock_lines)
    else:
        toolbox, mind, app = managed_classes(official,enable_stock=enable_stock,stock_lines=stock_lines,
                                             native_customer_context_factory=native_factory)
    if forum_operator is not None:
        from importlib.util import module_from_spec, spec_from_file_location
        from types import SimpleNamespace
        # Capture the original SDK class before the launcher installs managed Mind.
        native_sdk=SimpleNamespace(Mind=official.Mind)
        path=forum_operator/"deploy/forum_native_slate_runtime_v2_host3_20261126/r4_forum_slate_background.py"
        if hashlib.sha256(protected_native(path)).hexdigest()!="7552b87809756360b4d9ecce4ddfb796130bfab7dc1da6369af62620abf49790":
            raise RuntimeError("native forum slate background hook changed")
        spec=spec_from_file_location("verified_background_forum_slate",path)
        module=module_from_spec(spec)
        spec.loader.exec_module(module)
        mind=module.install_mind(official,mind,forum_operator)
        release=forum_operator/"deploy/forum_official_background_runtime_v1"
        manifest=protected_native(release/"MANIFEST.json")
        if hashlib.sha256(manifest).hexdigest()!="49854da01419b4a49b88a5d7123375ef03f1f7a182cceb3fe7b301c4d2594f2d":
            raise RuntimeError("official background host manifest changed")
        for name,pin in json.loads(manifest)["files"].items():
            relative=Path(name)
            if relative.is_absolute() or ".." in relative.parts or hashlib.sha256(protected_native(release/relative)).hexdigest()!=pin:
                raise RuntimeError("official background host source changed")
        path=release/"r4_forum_official_background_host.py"
        spec=spec_from_file_location("verified_official_background_tick",path)
        background=module_from_spec(spec)
        spec.loader.exec_module(background)
        selected_mind=mind
        class AutonomousForumMind(selected_mind):
            def __init__(self,root,agent,model,toolbox,ctx,roles):
                super().__init__(root,agent,model,toolbox,ctx,roles)
                coordinator=self.marketing_coordinator
                if coordinator is not None:
                    hook=background.install_tick(native_sdk,coordinator,forum_operator,Path(root),agent,model,ctx,stock=self.stock_coordinator)
                    coordinator.execute.audit=hook.audit
                    original_native_context=coordinator.execute.native_context
                    def audited_native_context(facts):
                        hook.audit("native_input",facts)
                        result=original_native_context(facts)
                        hook.audit("native_result",result)
                        return result
                    coordinator.execute.native_context=audited_native_context
                    self.official_forum_background=hook
        mind=AutonomousForumMind
    official.Toolbox = toolbox
    official.Mind = mind
    official.agent_app = app


NATIVE_MANIFEST_SHA="f4b12edb4f7ba76e9690c71a146a49651dd05105e9887393c52b9c700361af11"
MANAGED_NATIVE_SHA="7504c9ed720d7b9a62bb36ddf34044bd0ce8b07625f15c04a94dc255284ff4d8"


def protected_native(path):
    info=path.lstat()
    if (path.resolve()!=path or not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid()
        or info.st_nlink!=1 or info.st_mode & 0o022):
        raise RuntimeError("unprotected native context artifact")
    return path.read_bytes()


def load_native_factory(operator,root):
    if root!=operator.parent/"round-4":
        raise RuntimeError("native customer context must use the registered shop root")
    freeze=operator/"deploy/native_customer_context_runtime_v2"
    meta=protected_native(freeze/"MANIFEST.json")
    if hashlib.sha256(meta).hexdigest()!=NATIVE_MANIFEST_SHA:
        raise RuntimeError("frozen native context manifest changed")
    for name,digest in json.loads(meta)["file_sha256"].items():
        relative=Path(name)
        if relative.is_absolute() or ".." in relative.parts or hashlib.sha256(
            protected_native(freeze/relative)).hexdigest()!=digest:
            raise RuntimeError("frozen native context file changed")
    managed=protected_native(root/"codex-r4/managed_runtime.py")
    if hashlib.sha256(managed).hexdigest()!=MANAGED_NATIVE_SHA:
        raise RuntimeError("installed runtime lacks the reviewed customer hook")
    sys.path.insert(0,str(freeze))
    import native_context_runtime
    return native_context_runtime.factory(operator,freeze)


PUBLIC_REPLY_MANIFEST_SHA="9840b80ee4dcc2e6a02dca5142445e874c83d93d14f50f78e1fbb0b61c1188dc"
PUBLIC_REPLY_RELEASE="public_product_reply_runtime_v4b"


def load_public_options(operator,root,official,*,check):
    if root!=operator.parent/"round-4":
        raise RuntimeError("public response must use the registered shop root")
    freeze=operator/"deploy"/PUBLIC_REPLY_RELEASE
    release_info=freeze.lstat()
    if (freeze.resolve()!=freeze or not stat.S_ISDIR(release_info.st_mode)
        or release_info.st_uid!=os.getuid() or release_info.st_mode & 0o022):
        raise RuntimeError("unprotected public response package")
    raw=protected_native(freeze/"MANIFEST.json")
    if hashlib.sha256(raw).hexdigest()!=PUBLIC_REPLY_MANIFEST_SHA:
        raise RuntimeError("public reply release manifest changed")
    manifest=json.loads(raw)
    files=manifest["file_sha256"]
    if manifest["renderer_version"]!=2 and not (check and PUBLIC_REPLY_RELEASE.endswith("-v1-test")):
        raise RuntimeError("public reply release requires reviewed renderer v2")
    for name,digest in files.items():
        relative=Path(name)
        if relative.is_absolute() or ".." in relative.parts or hashlib.sha256(
                protected_native(freeze/relative)).hexdigest()!=digest:
            raise RuntimeError("public reply package artifact changed")
    current=protected_native(root/"codex-r4/managed_runtime.py")
    if hashlib.sha256(current).hexdigest()!=MANAGED_NATIVE_SHA:
        raise RuntimeError("public reply host boundary baseline changed")
    sys.path.insert(0,str(freeze))
    from public_response_composition_candidate import managed_options
    pins={name.removeprefix("renderer/"):pin for name,pin in files.items() if name.startswith("renderer/")}
    return managed_options(operator,freeze,official,pins,check=check)


CATALOGUE_RELEASE="public_catalogue_runtime_v4f"
CATALOGUE_MANIFEST_SHA="7f542904fc84e44d92b2558e72146aa7863fdd8d9208ce45c98e5e5b397b24d6"


def load_catalogue_options(operator,root,official,*,check):
    if root!=operator.parent/"round-4":
        raise RuntimeError("public catalogue must use the registered shop root")
    freeze=operator/"deploy"/CATALOGUE_RELEASE
    release_info=freeze.lstat()
    if (freeze.resolve()!=freeze or not stat.S_ISDIR(release_info.st_mode)
        or release_info.st_uid!=os.getuid() or release_info.st_mode & 0o022):
        raise RuntimeError("unprotected public catalogue package")
    raw=protected_native(freeze/"MANIFEST.json")
    if hashlib.sha256(raw).hexdigest()!=CATALOGUE_MANIFEST_SHA:
        raise RuntimeError("public catalogue release manifest changed")
    manifest=json.loads(raw)
    files=manifest["file_sha256"]
    for name,digest in files.items():
        relative=Path(name)
        if relative.is_absolute() or ".." in relative.parts or hashlib.sha256(
                protected_native(freeze/relative)).hexdigest()!=digest:
            raise RuntimeError("public catalogue package artifact changed")
    current=protected_native(root/"codex-r4/managed_runtime.py")
    if hashlib.sha256(current).hexdigest()!=MANAGED_NATIVE_SHA:
        raise RuntimeError("public catalogue host boundary baseline changed")
    sys.path.insert(0,str(freeze))
    from public_catalogue_composition_candidate import managed_options
    pins={name.removeprefix("catalogue/"):pin for name,pin in files.items() if name.startswith("catalogue/")}
    return managed_options(operator,freeze,official,pins,check=check)



COLD_STOCK_OVERLAY_SHA = "a8a620c12961ee5a058367bbbbf48fe2c944d2c5c7367241f563709f1abe94a5"


def load_cold_stock_overlay(operator, root, official):
    from types import ModuleType

    folder = operator / "deploy/main_cold_stock_admission_v2"
    raw = protected_native(folder / "MANIFEST.json")
    if hashlib.sha256(raw).hexdigest() != COLD_STOCK_OVERLAY_SHA:
        raise RuntimeError("cold stock overlay manifest changed")
    manifest = json.loads(raw)
    if (manifest.get("schema") != "r4-main-cold-stock-admission.v1"
            or set(manifest["files"]) != {"managed_catalogue_runtime.py", "stock_liquidity_admission.py"}):
        raise RuntimeError("invalid cold stock overlay manifest")

    def load_source(name):
        path = folder / (name + ".py")
        source = protected_native(path)
        if hashlib.sha256(source).hexdigest() != manifest["files"][path.name]:
            raise RuntimeError("cold stock overlay source changed")
        module = ModuleType(name)
        module.__file__ = str(path)
        exec(compile(source, str(path), "exec"), module.__dict__)
        return module

    # Validate exact source and compile the reviewed bytes, never a cached pyc.
    if "stock_liquidity_admission" in sys.modules:
        raise RuntimeError("cold stock verifier already imported")
    sys.modules["stock_liquidity_admission"] = load_source("stock_liquidity_admission")
    managed = load_source("managed_catalogue_runtime")

    def forum_validator(box, tool):
        path = root / "tools/forum_marketing"
        if Path(box.root) != root or Path(tool["dir"]) != path or tool.get("version") != 18:
            return False
        files = {name: protected_native(path / name) for name in manifest["forum18"]}
        observed = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
        if observed != manifest["forum18"]:
            return False
        permission = official.forge_runner.parse_permission(files["permission.yml"].decode())["permission"]
        return permission == tool["perm"] == {
            "network": ["market.ourolabs.ai", "127.0.0.1"], "write": ["state/r4-benefits"],
            "identity": ["shop"], "pay_limit": 0, "timeout": 150,
        }

    return managed, forum_validator

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "run"])
    parser.add_argument("--operator-dir", type=Path, required=True)
    parser.add_argument("--agent-root", type=Path, required=True)
    access = parser.add_mutually_exclusive_group()
    access.add_argument("--public-url")
    access.add_argument("--tunnel", action="store_true")
    parser.add_argument("--port", type=int)
    parser.add_argument("--owner-file", type=Path)
    parser.add_argument("--enable-procurement", action="store_true")
    parser.add_argument("--procurement-lines", type=int, choices=range(1,11), default=10)
    parser.add_argument("--enable-native-customer-context", action="store_true")
    parser.add_argument("--enable-public-product-reply", action="store_true")
    parser.add_argument("--enable-public-catalogue",action="store_true")
    args = parser.parse_args()
    catalogue_env=os.environ.get("R4_ENABLE_PUBLIC_CATALOGUE","0")
    if catalogue_env not in ("0","1"):
        parser.error("invalid public catalogue opt-in")
    public_env=os.environ.get("R4_ENABLE_PUBLIC_PRODUCT_REPLY","0")
    if public_env not in ("0","1"):
        parser.error("invalid public product reply opt-in")
    native_env=os.environ.get("R4_ENABLE_NATIVE_CUSTOMER_CONTEXT","0")
    if native_env not in ("0","1"):
        parser.error("invalid native customer context opt-in")
    operator = args.operator_dir.resolve(strict=True)
    root = args.agent_root.resolve(strict=True)
    verify_kit(operator)
    config = json.loads((root / "agent.json").read_text(encoding="utf-8"))
    if config.get("llm") != {"base": "market"}:
        parser.error("the managed runtime uses the existing class market model only")
    sys.path.insert(0, str(operator / "kit"))
    import agent_kit as official

    forum_env=os.environ.get("R4_ENABLE_NATIVE_FORUM_SLATE","0")
    if forum_env not in ("0","1") or forum_env=="1" and not args.enable_procurement:
        parser.error("native forum slate requires the existing background lane")
    native_enabled=args.enable_native_customer_context or native_env=="1"
    public_enabled=args.enable_public_product_reply or public_env=="1"
    catalogue_enabled=args.enable_public_catalogue or catalogue_env=="1"
    catalogue_options=load_catalogue_options(operator,root,official,check=args.action=="check") if catalogue_enabled else None
    catalogue_managed = None
    if catalogue_enabled and args.enable_procurement:
        catalogue_managed, forum_validator = load_cold_stock_overlay(operator, root, official)
        catalogue_options = dict(catalogue_options, forum_validator=forum_validator)
    public_options=load_public_options(operator,root,official,check=args.action=="check") if public_enabled and not catalogue_enabled else None
    native=load_native_factory(operator,root) if native_enabled and not public_enabled and not catalogue_enabled else None
    install(official,enable_stock=args.enable_procurement,stock_lines=args.procurement_lines,
            native_factory=native,public_options=public_options,catalogue_options=catalogue_options,
            forum_operator=operator if forum_env=='1' else None,catalogue_managed=catalogue_managed)
    if args.action == "check":
        # Loading and checking provenance does not construct a signer or join.
        toolbox = official.Toolbox(root, {"tokens": {}, "addresses": {}})
        toolbox.validate()
        print(json.dumps({"official_kit_files_verified": 7, "a2a": "a2a_info",
                          "class_model": "market", "model_tools": ["shop_info"], "background_procurement": args.enable_procurement,
                          "native_customer_context":(native_enabled or public_enabled) and not catalogue_enabled,
                          "public_product_reply":public_enabled and not catalogue_enabled,"public_catalogue":catalogue_enabled,"joined_or_started": False}, ensure_ascii=False))
        return
    if not args.owner_file or not (args.public_url or args.tunnel):
        parser.error("approved launch requires --owner-file and --public-url or --tunnel")
    if args.public_url and not args.public_url.startswith("https://"):
        parser.error("the registered endpoint must use HTTPS")
    if not all((root / f"{role}_wallet.key").is_file() for role in ("shop", "buyer")):
        parser.error("existing wallet files are required")
    try:
        registered_party()
    except (Unavailable, httpx.HTTPError, OSError, ValueError, TypeError, AttributeError):
        parser.error("could not verify that the registered Round 4 shop still exists")
    official.mk.Market = market_class(official.mk.Market, root)
    owner = args.owner_file.read_text(encoding="utf-8").strip()
    if not owner:
        parser.error("owner file is empty")
    os.umask(0o077)
    os.environ.pop("MARKET_OWNER", None)
    os.environ["AGENT_LLM_BASE"] = "market"
    os.environ.pop("AGENT_LLM_KEY", None)
    os.environ.pop("AGENT_LLM_MODEL", None)
    official.cmd_run(argparse.Namespace(dir=str(root), market=MARKET, name=SHOP, owner=owner, port=args.port,
                                        public_url=args.public_url, tunnel=args.tunnel, buyer_only=False,
                                        with_buyer=False, app=None))


if __name__ == "__main__":
    main()

