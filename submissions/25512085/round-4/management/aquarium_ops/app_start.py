from release import K, source, change, install

PIN = "c98b4ee5a86395e19bd68158879be79b518cd394a8ce3ab55e6bfd7c3172f5c7"


def deploy():
    path = K / "agent_kit.py"
    text = source(path, PIN)
    text = change(text, '''                app_tunnel, aurl = start_miniapp_tunnel(a.app)
                ctx["deny_hosts"] = ctx["deny_hosts"] + [aurl.split("//", 1)[1]]
                links.append(aurl + "/")''', '''                # Keep a joined shop while the separately gated app waits for its URL.
                app_tunnel = recover_miniapp_tunnel(None, a.app, ctx)''')
    install(path, text, PIN, apply=True)
    connector = K / "market_kit.py"
    pin = "0828b51df79a1e306681bd4c9b649b712642ca530c899546735322e39d450d83"
    code = source(connector, pin)
    code = change(code, "                    if url is None:", '''                    if url is None and ("ERR" in line or "failed" in line.lower()):
                        kind = next((s for s in ("429","403","502","503","504","timeout","certificate",
                                    "unmarshal","unexpected","dns","refused","reset","eof","tls","quic")
                                     if s in line.lower()),"allocation")
                        print("[connector] "+kind, file=sys.stderr, flush=True)
                    if url is None:''')
    install(connector, code, pin, apply=True)
