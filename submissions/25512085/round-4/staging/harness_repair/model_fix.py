"""Build the Model transport and shutdown candidate from the pinned kit."""
import ast
import hashlib
import textwrap


# Exact LF-normalized method from df87e545. Unrelated edits may coexist.
_METHOD_SHA256 = "c5e49cc00127b4e2d9ea350e697071829b7c12938a159d8692cc6e3e132051d9"
_INIT = """\
        self._completion_lock = threading.Lock()
        self._completion_children = {}
        self._completion_closed = False
"""
_CHILD_HEAD = """\
import base64
import http.client
import json
import socket
import sys
import urllib.error
import urllib.request

class ModelResponseError(OSError):
    pass

url, body, headers = json.load(sys.stdin.buffer)
req = urllib.request.Request(url, data=body.encode(), headers=headers)
box = {}

"""
_CHILD_TAIL = """
def error_record(error):
    if isinstance(error, ModelResponseError):
        return ["response_error", str(error)]
    if isinstance(error, urllib.error.URLError):
        return ["url_error", error_record(error.reason)]
    if isinstance(error, http.client.RemoteDisconnected):
        return ["remote_disconnected"]
    if isinstance(error, http.client.IncompleteRead):
        return ["incomplete_read", base64.b64encode(error.partial).decode("ascii"), error.expected]
    if isinstance(error, http.client.LineTooLong):
        for field in ("header line", "status line", "chunk size", "trailer line"):
            if error.args == http.client.LineTooLong(field).args:
                return ["line_too_long", field]
    if isinstance(error, (ConnectionError, socket.gaierror)):
        # These structured system errors preserve errno/WinError and the OS
        # message. Do not forward arbitrary exception strings or filenames.
        if isinstance(error.errno, int) and isinstance(error.strerror, str):
            return ["system_error", isinstance(error, socket.gaierror), error.errno,
                    error.strerror, getattr(error, "winerror", None)]
    if isinstance(error, TimeoutError):
        message = "The read operation timed out" if error.args == ("The read operation timed out",) else "timed out"
        return ["timeout", message]
    return ["opaque"]

call()
error = box.get("err")
packet = ["error", error_record(error)] if error is not None else ["out", box["out"]]
sys.stdout.buffer.write(json.dumps(packet).encode())
"""
_PARENT = """\
        payload = json.dumps((req.full_url, req.data.decode(), req.headers)).encode()
        timeout_message = f"the model did not answer within {timeout} s"
        deadline = None if timeout is None else started + timeout

        # A separate interpreter owns the socket (and DNS/TLS work). It does
        # not import the kit. Only our private pipes carry request/result data.
        # A pipe pump covers blocked writes on older Windows Python versions.
        channel = {}
        finished = threading.Event()
        process = pump = None

        def exchange(child):
            try:
                channel["out"], _ = child.communicate(payload)
            except Exception:
                channel["failed"] = True
            finally:
                finished.set()

        def reap(child):
            # Called under the model lock. Keep registration until cleanup
            # completes, so close() can retry after an interrupted finally.
            if child.poll() is None:
                child.kill()
            if pump is not None and pump.ident is not None:
                finished.wait()
                pump.join()
            child.wait()
            child.stdin.close()
            child.stdout.close()
            self._completion_children.pop(child, None)

        try:
            # Admission and registration are atomic with respect to close.
            with self._completion_lock:
                if self._completion_closed:
                    raise ModelResponseError("model is closed")
                if deadline is not None and time.monotonic() >= deadline:
                    raise TimeoutError(timeout_message)
                process = subprocess.Popen([sys.executable, "-I", "-S", "-c", child_source],
                                           stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                           stderr=subprocess.DEVNULL)
                self._completion_children[process] = reap
                pump = threading.Thread(target=exchange, args=(process,), name="model-complete-pipe")
                pump.start()
            ready = finished.wait(None if deadline is None else max(0, deadline - time.monotonic()))
            expired = not ready or (deadline is not None and time.monotonic() >= deadline)
        finally:
            if process is not None:
                with self._completion_lock:
                    reap(process)
                    closed = self._completion_closed
                    code = process.returncode
                process = None  # Do not retain the Windows process handle in a traceback.
                pump = None
        if closed:
            raise ModelResponseError("model is closed")
        if expired:
            raise TimeoutError(timeout_message)
        if code != 0 or channel.get("failed") or not channel.get("out"):
            raise ModelResponseError("completion worker failed")
        tag, value = json.loads(channel["out"])
        if deadline is not None and time.monotonic() >= deadline:
            raise TimeoutError(timeout_message)

        def restore(record):
            kind, *data = record
            if kind == "response_error":
                return ModelResponseError(data[0])
            if kind == "url_error":
                return urllib.error.URLError(restore(data[0]))
            if kind == "remote_disconnected":
                return http.client.RemoteDisconnected("Remote end closed connection without response")
            if kind == "incomplete_read":
                return http.client.IncompleteRead(base64.b64decode(data[0]), data[1])
            if kind == "line_too_long":
                return http.client.LineTooLong(data[0])
            if kind == "system_error":
                dns, number, message, winerror = data
                if dns:
                    return socket.gaierror(number, message)
                if winerror is not None:
                    return OSError(number, message, None, winerror, None)
                return OSError(number, message)
            if kind == "timeout":
                return TimeoutError(data[0])
            return OSError("model request failed")

        if tag == "error":
            raise restore(value)
        return value
"""
_CLOSE = """\
    def close(self):
        \"\"\"Reject new calls and synchronously stop and reap active requests.\"\"\"
        with self._completion_lock:
            self._completion_closed = True
            for child in self._completion_children:
                if child.poll() is None:
                    child.kill()
            for child, reap in tuple(self._completion_children.items()):
                reap(child)
"""


def apply(source: str) -> str:
    """Change only Model initialization and its transport/shutdown methods."""
    tree = ast.parse(source.removeprefix("\ufeff"))
    models = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Model"]
    if len(models) != 1:
        raise ValueError("expected one Model class")
    model = models[0]
    definitions = [member for member in model.body if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))]
    methods = {member.name: member for member in definitions}
    if len(definitions) != len(methods) or not {"complete", "__init__"} <= methods.keys() or "close" in methods:
        raise ValueError("unexpected Model methods")
    method = methods["complete"]
    lines = source.splitlines(keepends=True)
    start, end = method.lineno - 1, method.end_lineno
    init_position = methods["__init__"].lineno
    if lines[init_position - 1].rstrip() != "    def __init__(self, agent, market=None, ctx=None):":
        raise ValueError("Model.__init__ signature differs from the baseline")
    original = "".join(lines[start:end])
    baseline = original.replace("\r\n", "\n")
    if hashlib.sha256(baseline.encode("utf-8")).hexdigest() != _METHOD_SHA256:
        raise ValueError("Model.complete differs from the df87e545 baseline")

    prelude, network = baseline.split("        box = {}\n\n", 1)
    network = network.split("        t = threading.Thread", 1)[0]
    child = _CHILD_HEAD + textwrap.dedent(network) + _CHILD_TAIL
    prelude = prelude.replace(
        "        key = self.key\n",
        "        import http.client\n        import textwrap\n\n"
        "        started = time.monotonic()\n        key = self.key\n",
        1,
    )
    # Keep the original HTTP/JSON code readable inside the generated method.
    child_literal = ('        child_source = textwrap.dedent(r"""\n'
                     + textwrap.indent(child, "        ") + '        """)\n')
    updated = prelude + child_literal + _PARENT + "\n" + _CLOSE
    init = _INIT
    if lines[start].endswith("\r\n"):
        updated = updated.replace("\n", "\r\n")
        init = init.replace("\n", "\r\n")
    return "".join(lines[:init_position]) + init + "".join(lines[init_position:start]) + updated + "".join(lines[end:])
