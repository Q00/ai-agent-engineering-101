#!/usr/bin/env python3
"""Run the shared Round 4 CLI with a bridge-aware model response reader."""

import json
import re
import sys
import threading
import urllib.error
import urllib.request

from codex_keepalive import ERROR_MESSAGES, scripts_dir


def response_error(payload, status=None):
    """Reconstruct messages locally; never expose remote text or arbitrary identifiers."""
    error = payload.get("error") if isinstance(payload, dict) else None
    code = error.get("code") if isinstance(error, dict) else None
    prefix = "Model bridge" if status is None else f"Model HTTP {status}"
    if not isinstance(code, str) or code not in ERROR_MESSAGES:
        return OSError(f"{prefix}: request failed.")
    request_id = error.get("request_id")
    suffix = f" (request {request_id})" if isinstance(request_id, str) and re.fullmatch(r"[0-9a-f]{32}", request_id) else ""
    kind = TimeoutError if code == "timeout" else OSError
    return kind(f"{prefix}: {code}: {ERROR_MESSAGES[code]}{suffix}")


def bridge_model(kit):
    class BridgeModel(kit.Model):
        def complete(self, messages, max_tokens=4000, timeout=180):
            # Match the shared Model.complete request and timeout semantics. Only response handling changes.
            key = self.key
            if self.ctx is not None:
                key = next((t for t in self.ctx["tokens"].values() if t), "")
            body = {"model": self.model, "messages": messages, "max_tokens": max_tokens}
            req = urllib.request.Request(
                self.base + "/chat/completions", data=json.dumps(body).encode(),
                headers={"authorization": "Bearer " + key, "content-type": "application/json",
                         "user-agent": f"agent-market-kit/{kit.KIT_VERSION}"},
            )
            box = {}

            def call():
                try:
                    with urllib.request.urlopen(req, timeout=60) as response:
                        raw = response.read(262145)
                    if len(raw) > 262144:
                        box["err"] = OSError("Model response exceeded the bridge size limit.")
                        return
                    payload = json.loads(raw)
                    if isinstance(payload, dict) and "error" in payload:
                        box["err"] = response_error(payload)
                        return
                    try:
                        content = payload["choices"][0]["message"].get("content") or ""
                        if not isinstance(content, str):
                            raise TypeError
                    except (AttributeError, IndexError, KeyError, TypeError):
                        box["err"] = OSError("Model response did not contain a valid completion.")
                    else:
                        box["out"] = content
                except urllib.error.HTTPError as exc:
                    try:
                        with exc:
                            payload = json.loads(exc.read(4096))
                    except Exception:
                        payload = None
                    box["err"] = response_error(payload, exc.code)
                except TimeoutError:
                    box["err"] = TimeoutError("The model connection timed out.")
                except (ValueError, RecursionError):
                    box["err"] = OSError("Model response was not valid JSON.")
                except Exception:
                    box["err"] = OSError("The model request could not be completed.")

            thread = threading.Thread(target=call, daemon=True)
            thread.start()
            thread.join(timeout)
            if thread.is_alive():
                raise TimeoutError(f"the model did not answer within {timeout} s")
            if "err" in box:
                raise box["err"] from None
            return box["out"]

    return BridgeModel


def main():
    sys.path.insert(0, str(scripts_dir()))
    import agent_kit
    import miniapp
    from codedesk_forge import toolbox_class
    from codedesk_web import wrap_app

    agent_kit.Model = bridge_model(agent_kit)
    agent_kit.Toolbox = toolbox_class(agent_kit)
    miniapp.app = wrap_app(miniapp, agent_kit)
    agent_kit.main()


if __name__ == "__main__":
    main()
