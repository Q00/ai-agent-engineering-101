"""Use verified shared clearance pricing in the existing publisher."""
from hashlib import sha256
from pathlib import Path
from threading import RLock
from types import ModuleType


BASE = Path("codex-r4/forum-marketing-15-frozen.py")
BASE_SHA = "ade6803aa1e36c5d48a744cddf59637a29b44d040d1866b0a6ed1de54a56ff22"
ISSUER = Path("tools/a2a_info/logic.py")
ISSUER_SHA = "d3531bfb2ddab313749f60249dc96419f819d341bdf82ce382e6c2dc9e6d3eeb"
LOCK = RLock()
OWNER = None


def pinned_module(path, digest, name):
    path = path.absolute()
    if path.resolve(strict=True) != path:
        raise ValueError("unexpected publisher dependency path")
    source = path.read_bytes()
    if sha256(source).hexdigest() != digest:
        raise ValueError("publisher dependency changed")
    module = ModuleType(name)
    module.__file__ = str(path)
    exec(compile(source, str(path), "exec"), vars(module))
    return module


def bind_publisher(parent, install_pricing):
    install_pricing(vars(parent.shop))
    if getattr(parent, "_r4_first_message_example", False):
        return
    original_render = parent.render

    def render(offer, thread, shop_url, now):
        text = original_render(offer, thread, shop_url, now)
        sku = offer["sku"]
        previous = (f"{parent.shop.SHOP} ({shop_url})에 A2A로 '{sku} 재고와 가격을 확인해 주세요'라고 먼저 문의해 주세요. "
                    f"구매를 결정하면 '{sku} 지금 구매할게요'라고 보내 결제권을 받으세요. "
                    "시장 수수료·가스는 결제 조건에서 확인합니다.")
        example = (f"재고·가격만 확인하셔도 됩니다. 구매를 원하시면 {parent.shop.SHOP} ({shop_url})에 "
                   f"첫 A2A 메시지로 ‘{sku} {offer['grade']}등급 재고가 있고 상품가가 "
                   f"{offer['price']:,} 크레딧 이하면 서명된 결제권을 보내 주세요’처럼 요청하고 필요한 조건을 함께 적어 주세요. "
                   "조건을 확인할 수 있으면 그 답변에서 결제권을 보내 드립니다. 시장 수수료·가스는 결제권에서 확인할 수 있습니다.")
        if text.count(previous) != 1:
            raise ValueError("pinned contact paragraph changed")
        if offer["grade"] == "C":
            low_margin = "C등급이므로 낮은 마진으로 빠른 판매를 우선한 가격입니다."
            if text.count(low_margin) != 1:
                raise ValueError("pinned C-grade price paragraph changed")
            text = text.replace(low_margin, "재고비를 줄이기 위한 C등급 재고정리 특가입니다.", 1)
        if getattr(parent.shop, "_r4_clearance_recovery_bps", None) == 1000:
            text += "\n보관비 절감을 위한 잔여 재고 처분가입니다. 현재 등급과 구성을 확인하고 구매해 주세요."
        return text.replace(previous, example, 1)

    parent.render = render
    parent._r4_first_message_example = True


def load_owner():
    publisher = pinned_module(BASE, BASE_SHA, "c_clearance_forum_v15")
    issuer = pinned_module(ISSUER, ISSUER_SHA, "c_clearance_shared_pricing")
    hook = publisher.hook_window_loader

    def hook_with_pricing(module):
        module = hook(module)
        load = module.load_owner

        def load_with_pricing():
            owner = load()
            original = owner.load_v9

            def load_v9():
                impl = original()
                bind_publisher(impl.PARENT, issuer.install_clearance_pricing)
                return impl

            owner.load_v9 = load_v9
            return owner
        module.load_owner = load_with_pricing
        return module
    publisher.hook_window_loader = hook_with_pricing
    return publisher


def run(args, kit):
    global OWNER
    try:
        with LOCK:
            if OWNER is None:
                OWNER = load_owner()
            return OWNER.run(args, kit)
    except (OSError, ValueError, AttributeError, KeyError, RuntimeError):
        return {"status": "hold"}
