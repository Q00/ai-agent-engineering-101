"""Source edits for the pinned production kit. No access to a running agent."""
from textwrap import indent


def apply(source):
    def edit(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f"unexpected baseline anchor: {old[:66]}")
        source = source.replace(old, new)

    def section(start, stop, new):
        a = source.index(start)
        edit(source[a:source.index(stop, a)], new)

    section("    def listing(self):", "    def read(self, name):", '''    def tool_rows(self, allowed=None):
        """Single locked snapshot for ranking and display, independent of presentation syntax."""
        with self.lock:
            rows = []
            for name, tool in self.tools.items():
                if allowed is not None and name not in allowed:
                    continue
                stats = self.stats.get(name, {})
                description = tool["description"]
                line = (f"- {name} (v{tool['version']}, used {stats.get('uses', 0)}, "
                        f"failed {stats.get('fails', 0)}): {description}")
                rows.append({"name": name, "description": description, "line": line})
            return rows

    def listing(self):
        return "\\n".join(row["line"] for row in self.tool_rows()) or "(none yet: request tools via the operations queue)"

''')
    edit('        except Exception:\n            pass\n        if card:',
         '        except Exception as exc:\n            log(f"[harness_bdi] context unavailable: {type(exc).__name__}")\n        if card:')
    section("        _raw_listing = self.toolbox.listing()", "        if self.app_tools:", '''        customers = [e for e in events or () if e.kind == "a2a"]
        restricted = bool(customers and "shop" in self.roles)
        rows = self.toolbox.tool_rows(A2A_ACTIONS if restricted else None)
        tools_block = "Your tools:\\n" + ("\\n".join(row["line"] for row in rows) or "(none available)")
        try:
            import harness_tool_router as router
            analytics = router.analyze_transitions(self.root / "logs" / "react.jsonl", max_lines=600)
            if customers and rows:
                query = " ".join(str(e.text or "") for e in customers)
                by_name = {row["name"]: row["line"] for row in rows}
                ranked = router.select_top_k(query, rows, analytics, k=5)
                tools_block = (f"Your tools selected for this inquiry (up to 5 of {len(rows)}):\\n"
                               + "\\n".join(by_name[item["tool"]] for item in ranked))
            if not restricted:
                flows = [f"{t['flow']} ({t['success_rate']}%)" for t in (analytics.get("transitions") or [])[:4]]
                if flows:
                    tools_block += "\\nProven tool transitions: " + ", ".join(flows)
        except Exception as exc:
            log(f"[harness_tool_router] ranking unavailable: {type(exc).__name__}")
        parts.append(tools_block)
''')
    edit('        if self.app_tools:\n            parts.append', '        if self.app_tools and not restricted:\n            parts.append')
    edit(r'system + "\\nA2A', r'system + "\nA2A')
    edit(r'policy_prefix + "\\n" + text', r'policy_prefix + "\n" + text')
    edit("            ref, policy_context = None, None", "            ref, policy_context, reply_by = None, None, None")
    edit("                raw = self.model.complete(model_input)", '''                # The real HTTP transport must not keep a request alive beyond the
                # first waiting customer's deadline. Keep the one-argument API
                # for local/non-HTTP model adapters used by isolated replays.
                reply_by = min((ev.reply_by for ev in waiting if ev.reply_by is not None), default=None)
                if reply_by is not None and isinstance(self.model, Model):
                    budget = min(180, reply_by - time.monotonic())
                    if budget <= 0:
                        continue
                    raw = self.model.complete(model_input, timeout=budget)
                else:
                    raw = self.model.complete(model_input)''')
    edit('as e:\n                if self.liveness is not None:\n                    self.liveness.observe("model_retry"',
         '''as e:
                if isinstance(e, TimeoutError) and reply_by is not None and time.monotonic() >= reply_by:
                    # A customer's expired wait is not a provider outage.
                    log("[mind] customer response deadline elapsed")
                    continue
                if self.liveness is not None:
                    self.liveness.observe("model_retry"''')
    edit('                secs = max(30, min(int(args.get("seconds") or 300) if str(args.get("seconds", "")).isdigit() else 300, 3600))',
         '''                value = args.get("seconds")
                try:
                    secs = 300 if isinstance(value, bool) else max(30, min(int(float(value)), 3600))
                except (TypeError, ValueError, OverflowError):
                    secs = 300''')
    edit('            while len(histories) > 300:', '            del hist[:-40]  # 20 most recent request/reply pairs\n            while len(histories) > 300:')

    # Cover directory lookup / Mind initialization as well as the serving loop.
    start = '    if "shop" in roles:\n        toolbox.forge_supply_activity = SupplyActivity(d)'
    block = source[source.index(start):source.index("    procs, public, app_tunnel")]
    edit(block + "    procs, public, app_tunnel = [], [None], None\n    try:\n",
         "    procs, public, app_tunnel = [], [None], None\n    try:\n" + indent(block, "    "))
    start = "        if True:                                        # every agent has an endpoint, whatever its roles\n"
    block = source[source.index(start) + len(start):source.index('        if "shop" in roles:\n            j = market.join("shop"')]
    edit(start + block, "".join(line[4:] for line in block.splitlines(keepends=True)))
    edit("        def promo_forum_once():\n            while True:",
         "        def promo_forum_once():\n            while not toolbox.stop_rescan.is_set():")
    edit("                time.sleep(15)\n        threading.Thread(target=promo_forum_once",
         "                if toolbox.stop_rescan.wait(15):\n                    break\n        threading.Thread(target=promo_forum_once")
    edit("    finally:\n        for p in procs + [app_tunnel]:\n            mk.stop(p)",
         """    finally:
        toolbox.stop_rescan.set()
        try:
            model.close()
        finally:
            for p in procs + [app_tunnel]:
                mk.stop(p)""")
    return source
