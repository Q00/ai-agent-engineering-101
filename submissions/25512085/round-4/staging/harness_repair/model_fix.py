"""Build a reviewable Model.complete-only candidate from the pinned kit."""
import ast
import hashlib
import textwrap


# Exact LF-normalized method from df87e545. Unrelated edits may coexist.
_METHOD_SHA256 = "c5e49cc00127b4e2d9ea350e697071829b7c12938a159d8692cc6e3e132051d9"
_CHILD_HEAD = """\
import json
import pickle
import sys
import urllib.error
import urllib.request

class ModelResponseError(OSError):
    pass

req = pickle.load(sys.stdin.buffer)
box = {}

"""
_CHILD_TAIL = """
call()
error = box.get("err")
if isinstance(error, ModelResponseError):
    packet = ("response_error", str(error))
elif error is not None:
    packet = ("error", error)
else:
    packet = ("out", box["out"])
pickle.dump(packet, sys.stdout.buffer)
"""
_PARENT = """\
        payload = pickle.dumps(req)
        timeout_message = f"the model did not answer within {timeout} s"
        deadline = None if timeout is None else started + timeout
        if deadline is not None and time.monotonic() >= deadline:
            raise TimeoutError(timeout_message)

        # A separate interpreter owns the socket (and DNS/TLS work). It does
        # not import the kit. Only our private pipes carry request/result data.
        # Use one joined pipe pump so the deadline also covers large writes on
        # Python/Windows versions whose communicate(timeout=...) cannot.
        channel = {}
        with subprocess.Popen([sys.executable, "-I", "-S", "-c", child_source],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as process:
            def exchange():
                try:
                    channel["out"], _ = process.communicate(payload)
                except Exception as e:
                    channel["err"] = e

            pump = threading.Thread(target=exchange, name="model-complete-pipe")
            try:
                pump.start()
                pump.join(None if deadline is None else max(0, deadline - time.monotonic()))
                expired = pump.is_alive() or (deadline is not None and time.monotonic() >= deadline)
            finally:
                if process.poll() is None:
                    process.kill()
                # Killing the only peer unblocks the pump, even during pipe I/O.
                if pump.ident is not None:
                    pump.join()
                code = process.wait()
        process = None  # Do not keep a Windows process handle in an error traceback.
        if expired:
            raise TimeoutError(timeout_message)
        if "err" in channel:
            raise channel["err"]
        if code != 0 or not channel.get("out"):
            raise ModelResponseError("completion worker failed")
        tag, value = pickle.loads(channel["out"])  # Only the local child writes this pipe.
        if deadline is not None and time.monotonic() >= deadline:
            raise TimeoutError(timeout_message)
        if tag == "response_error":
            raise ModelResponseError(value)
        if tag == "error":
            raise value
        return value
"""


def apply(source: str) -> str:
    """Replace exactly the pinned method; preserve BOM, line endings and other text."""
    tree = ast.parse(source.removeprefix("\ufeff"))
    methods = [member for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Model"
               for member in node.body if isinstance(member, ast.FunctionDef) and member.name == "complete"]
    if len(methods) != 1:
        raise ValueError("expected one Model.complete")
    method = methods[0]
    lines = source.splitlines(keepends=True)
    start, end = method.lineno - 1, method.end_lineno
    original = "".join(lines[start:end])
    baseline = original.replace("\r\n", "\n")
    if hashlib.sha256(baseline.encode("utf-8")).hexdigest() != _METHOD_SHA256:
        raise ValueError("Model.complete differs from the df87e545 baseline")

    prelude, network = baseline.split("        box = {}\n\n", 1)
    network = network.split("        t = threading.Thread", 1)[0]
    child = _CHILD_HEAD + textwrap.dedent(network) + _CHILD_TAIL
    prelude = prelude.replace(
        "        key = self.key\n",
        "        import pickle\n        import textwrap\n\n"
        "        started = time.monotonic()\n        key = self.key\n",
        1,
    )
    # Keep the original HTTP/JSON code readable inside the generated method.
    child_literal = ('        child_source = textwrap.dedent(r"""\n'
                     + textwrap.indent(child, "        ") + '        """)\n')
    updated = prelude + child_literal + _PARENT
    if lines[start].endswith("\r\n"):
        updated = updated.replace("\n", "\r\n")
    return "".join(lines[:start]) + updated + "".join(lines[end:])
