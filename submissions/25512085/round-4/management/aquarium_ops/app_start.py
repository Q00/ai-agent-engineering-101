from release import K, source, change, install

PIN = "c98b4ee5a86395e19bd68158879be79b518cd394a8ce3ab55e6bfd7c3172f5c7"


def deploy():
    path = K / "agent_kit.py"
    text = source(path, PIN)
    text = change(text, '''            app_tunnel, aurl = start_miniapp_tunnel(a.app)
            ctx["deny_hosts"] = ctx["deny_hosts"] + [aurl.split("//", 1)[1]]
            links.append(aurl + "/")''', '''            # Never lose a joined shop while the separately gated app waits for its own URL.
            app_tunnel = recover_miniapp_tunnel(None, a.app, ctx)''')
    install(path, text, PIN, apply=True)
