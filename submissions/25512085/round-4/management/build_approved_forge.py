"""Build a candidate from the specifically reviewed Aquarium kit baseline."""
import hashlib
import json
from pathlib import Path
import shutil
import sys

BASE = "95cf7adef0631d2b855e1a429ac529be4509477a2d4fa8311da2d2adf0646d91"
DISABLED_BASE = "96c43d6b009a59de4284528bcd00bf255164261523906f6a1f15a5e817301581"
ACTIVE_BASE = "98e75e81daa34e7a8c836db8a1ab3d0959f0e76af6805dcb9e710936a1bd14be"
DIAGNOSTIC_BASE = "f8e1498e11db4338c68f469f699fede348c7c9e63cd4c3c724b108a6b5e8f8ca"
REQUEST_ID_BASE = "b690454a17236008ce6284f1f628fb48acfa7b41fc101f0cad319744138f8cbf"
GUIDANCE = (
    "간판·포럼 홍보·정산 조회는 하지 않는다. 손님 예외 응대와 사입 판단에 집중한다.\n"
    "도구 제작은 키트가 제시한 승인 ID·해시 그대로만 forge_tool로 호출한다. 임의 forge는 금지한다.\n"
    "손님 응대를 먼저 하고 최근 문의 90초 이상·활성 예약 0건·입고창 닫힘일 때만 제작한다.\n"
    "입고창이 열리면 supply_batch를 한 번 호출한다. 개별 supply_stock 호출은 사장님이 특정 상품을 지시했을 때만 한다."
)


def build(source, *, reservation=False):
    fingerprint = hashlib.sha256(source).hexdigest()
    if fingerprint not in (BASE, DISABLED_BASE, ACTIVE_BASE, DIAGNOSTIC_BASE, REQUEST_ID_BASE):
        raise ValueError("live kit baseline changed")
    nl = b"\r\n" if b"\r\n" in source else b"\n"

    def edit(old, new):
        nonlocal source
        old, new = (s.replace("\n", nl.decode()).encode() for s in (old, new))
        if source.count(old) != 1:
            raise ValueError("unexpected kit anchor")
        source = source.replace(old, new, 1)

    if fingerprint == REQUEST_ID_BASE:
        if reservation:
            edit("        threading.Thread(target=mind.loop, daemon=True).start()\n",
                 "        threading.Thread(target=mind.loop, daemon=True).start()\n"
                 "        if 'shop' in roles:\n"
                 "            from approved_forge_reservation_summary import loop as reservation_summary_loop\n"
                 "            threading.Thread(target=reservation_summary_loop, args=(d, toolbox.stop_rescan, log),\n"
                 "                             daemon=True, name='forge-reservations').start()\n")
        compile(source, "agent_kit.py", "exec")
        return source

    if fingerprint == DIAGNOSTIC_BASE:
        edit('        if {"approved_request_id", "approval_digest"} & args.keys():\n',
             '        if {"approved_request", "approved_request_id", "approval_digest"} & args.keys():\n')
        edit('                ref = ("Approved forge reference for an idle turn: " + json.dumps(offer)) if offer else None\n',
             '                ref = self.approved_forge.prompt(offer)\n')
        edit('                    self.approved_forge.delivery(ref)\n',
             '                    self.approved_forge.delivery(ref, offer)\n')
        edit('self.approved_forge.delivery_skip("customer_priority" if customer_ids else "no_offer")',
             'self.approved_forge.delivery_skip("customer_priority" if customer_ids else '
             '"already_delivered" if offer else "no_offer")')
        compile(source, "agent_kit.py", "exec")
        return source

    if fingerprint == ACTIVE_BASE:
        edit("        self.approved_forge = approved_forge.for_shop(self)\n",
             "        self.approved_forge = approved_forge.for_shop(self, log)\n")
        edit('        offer = self.approved_forge.offer()\n'
             '        if offer:\n'
             '            messages.append({"role": "user", "content": "Approved forge reference for an idle turn: " + json.dumps(offer)})\n',
             '')
        edit("                raw = self.model.complete(messages)\n",
             '                offer = self.approved_forge.offer() if not customer_ids else None\n'
             '                ref = ("Approved forge reference for an idle turn: " + json.dumps(offer)) if offer else None\n'
             '                model_input = messages + [{"role": "user", "content": ref}] if ref else messages\n'
             '                raw = self.model.complete(model_input)\n'
             '                if ref:\n'
             '                    self.approved_forge.delivery(ref)\n'
             '                elif "shop" in self.roles:\n'
             '                    self.approved_forge.delivery_skip("customer_priority" if customer_ids else "no_offer")\n')
        edit('                log(f"[mind] model call failed:',
             '                if ref:\n'
             '                    self.approved_forge.delivery_skip("model_call_failed")\n'
             '                log(f"[mind] model call failed:')
        edit('            if customer_ids and (name not in A2A_ACTIONS or (name == "reply" and args.get("to") not in customer_ids)):\n',
             '            if customer_ids and (name not in A2A_ACTIONS or (name == "reply" and args.get("to") not in customer_ids)):\n'
             '                if name == "forge_tool":\n'
             '                    self.approved_forge.call_result(args, {"status": "customer_priority"})\n')
        edit('                out = self.toolbox.forge(args, self.approved_forge)\n',
             '                out = self.toolbox.forge(args, self.approved_forge)\n'
             '                self.approved_forge.call_result(args, out)\n')
        compile(source, "agent_kit.py", "exec")
        return source

    if fingerprint == DISABLED_BASE:
        edit("        self.approved_forge = approved_forge.ApprovedForge()\n",
             "        self.approved_forge = approved_forge.for_shop(self)\n")
        compile(source, "agent_kit.py", "exec")
        return source

    edit("import sealed_cycle\n", "import sealed_cycle\nimport approved_forge\n")
    edit('    def forge(self, args):\n        return "error: direct forge is disabled; use the operation review queue"',
         '    def forge(self, args, approved):\n        if {"approved_request_id", "approval_digest"} & args.keys():\n'
         '            return approved.execute(args)\n        return self.request_forge(args)')
    edit('        self.wake_at, self.directory = 0.0, None\n',
         '        self.wake_at, self.directory = 0.0, None\n'
         '        self.approved_forge = approved_forge.ApprovedForge()\n')
    edit('        ordinary_messages = messages\n',
         '        offer = self.approved_forge.offer()\n'
         '        if offer:\n'
         '            messages.append({"role": "user", "content": "Approved forge reference for an idle turn: " '
         '+ json.dumps(offer)})\n'
         '        ordinary_messages = messages\n')
    edit('                out = self.toolbox.request_forge(args)\n',
         '                out = self.toolbox.forge(args, self.approved_forge)\n')
    compile(source, "agent_kit.py", "exec")
    return source


if __name__ == "__main__":
    argv = sys.argv[1:]
    reservation = "--reservation-summary" in argv
    base, target = map(Path, (arg for arg in argv if arg != "--reservation-summary"))
    baseline = base.read_bytes()
    candidate = build(baseline, reservation=reservation)
    fingerprint = hashlib.sha256(baseline).hexdigest()
    cutover = ("approved-forge-diagnostics-cutover.ps1" if fingerprint in (ACTIVE_BASE, DIAGNOSTIC_BASE)
               else "approved-forge-cutover.ps1")
    if fingerprint == REQUEST_ID_BASE:
        cutover = ("approved-forge-reservation-cutover.ps1" if reservation
                   else "approved-forge-multitool-cutover.ps1")
    target.mkdir()
    for name, data in (("agent_kit.py", candidate), ("agent_kit.before.py", base.read_bytes()),
                       ("agent.goal.append.txt", GUIDANCE.encode())):
        with (target / name).open("xb") as f:
            f.write(data)
    for name in ("approved_forge.py", "approved_forge_broker.py", "approved_forge_control.py", "approved_forge_fixture_runner.py",
                 "approved_forge_kernel_clone.py", "approved_forge_market.py", "check-approved-forge-kernel.ps1", "verify_approved_forge.py",
                 "check-approved-forge-acl.ps1", "approved_forge_worker_clone.py",
                 "approved_forge_worker.py", "approved-forge-install.ps1", "approved-forge-ops.ps1",
                 "dryrun.ps1", "restore-pointer.ps1", "switch-on.ps1", "switch-off.ps1",
                 "stage_approved_replacements.py",
                 "approved_forge_reservation_summary.py",
                 "approved-forge-switch.default.json", cutover):
        shutil.copyfile(Path(__file__).with_name(name),
                        target / ("cutover.ps1" if name == cutover else name))
    if fingerprint == DIAGNOSTIC_BASE:
        # Same operational routine, using the diagnostics release as its new baseline.
        ps = target / "cutover.ps1"
        text = ps.read_bytes()
        for old, new in {
            ACTIVE_BASE.upper(): DIAGNOSTIC_BASE.upper(),
            "D228A45D8198435B73F7603158CE57AD67D0BFCD8DBFB6CADAA8899B8A43AF61":
                "2BE70F170D4C2098931C9DB82CFA8A42914BA0E7DC2904FE2888CC18616BE77C",
            "1851981E0E206A7E77553DECA0040ECCB3B85BC5F38BD91D4910D8E825172006":
                "6B91BA0AA1BF4FCB618FFCDCC18D6679D803D74721CF5A3F8EC5FD87EE667724",
            "approved-forge-diagnostics-backup": "approved-forge-request-id-backup",
            "3a47752eb538de9b5caae7fe3dbfb61aa37632d25e463dc7149bc2aa1a7a587c":
                "547313131a963fe5e112000ece61479ca2d766ec8d53436a42f7b891bef3af4c",
            "-ne 80": "-ne 81",
            "v80 pin": "v81 pin",
            "--sales-version 80": "--sales-version 81",
            "--diagnostic-cutover": "--diagnostic-cutover --request-id-cutover",
            "AssertOff\nPlanAcl": "if($Mode -ne 'Check'){AssertOff}\nPlanAcl",
            "    AssertOff\n    'Diagnostic cutover Check passed": "    'Request-ID cutover Check passed",
        }.items():
            nl = "\r\n" if b"\r\n" in text else "\n"
            old, new = (s.replace("\n", nl).encode() for s in (old, new))
            if text.count(old) != 1:
                raise ValueError(f"unexpected diagnostics cutover anchor: {old}")
            text = text.replace(old, new)
        ps.write_bytes(text)
    manifest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in target.iterdir() if p.is_file()}
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
