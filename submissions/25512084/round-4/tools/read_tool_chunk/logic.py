import os
import re

_ALLOWED = {"permission.yml", "logic.py", "test.py"}
_MAX_LENGTH = 3000


def run(args, kit):
    if not isinstance(args, dict):
        return {"error": "invalid arguments"}
    name, filename = args.get("name"), args.get("filename")
    offset, length = args.get("offset", 0), args.get("length", _MAX_LENGTH)
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9_]+", name):
        return {"error": "invalid tool name"}
    if filename not in _ALLOWED:
        return {"error": "filename must be permission.yml, logic.py, or test.py"}
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        return {"error": "offset must be a nonnegative integer"}
    if isinstance(length, bool) or not isinstance(length, int) or not 1 <= length <= _MAX_LENGTH:
        return {"error": "length must be an integer from 1 to 3000"}

    # Search only plausible tool roots, never user-supplied paths. Requiring
    # the resolved tool directory's direct parent to equal the resolved root
    # prevents traversal and symlink escapes.
    roots = []
    try:
        roots.append(os.getcwd())
        roots.append(os.path.join(os.getcwd(), "tools"))
        here = os.path.dirname(os.path.abspath(__file__))
        roots.extend([here, os.path.dirname(here), os.path.dirname(os.path.dirname(here))])
    except Exception:
        pass
    seen = set()
    for root in roots:
        try:
            root = os.path.realpath(root)
            if root in seen:
                continue
            seen.add(root)
            candidate = os.path.join(root, name)
            tool_dir = os.path.realpath(candidate)
            if os.path.dirname(tool_dir) != root or not os.path.isdir(tool_dir):
                continue
            target = os.path.realpath(os.path.join(tool_dir, filename))
            if os.path.dirname(target) != tool_dir or not os.path.isfile(target):
                continue
            with open(target, "r", encoding="utf-8") as f:
                f.seek(offset)
                content = f.read(length)
                next_offset = offset + len(content)
                f.seek(0, os.SEEK_END)
                eof = next_offset >= f.tell()
            return {"name": name, "filename": filename, "offset": offset,
                    "content": content, "next_offset": next_offset, "eof": eof}
        except (OSError, UnicodeError, ValueError):
            continue
    return {"error": "tool or permitted file not found"}
