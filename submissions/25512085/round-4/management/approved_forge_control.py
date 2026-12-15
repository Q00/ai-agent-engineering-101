"""Operator-only control for the cloned pilot; never points at live tools."""
import argparse
import os
from pathlib import Path
import tempfile

from approved_forge import canonical
from approved_forge_broker import Broker, create


def set_switch(service, enabled):
    if type(enabled) is not bool:
        raise ValueError("expected boolean")
    # The same lock guards pointer mutation. A stop never reports success
    # while another process is committing a pointer.
    create(service.publish_lock, b"")
    try:
        with tempfile.NamedTemporaryFile(dir=service.root, prefix=".switch-", delete=False) as tmp:
            path = Path(tmp.name)
            try:
                tmp.write(canonical({"enabled": enabled}))
                tmp.flush()
                os.fsync(tmp.fileno())
            except BaseException:
                tmp.close()
                path.unlink(missing_ok=True)
                raise
        try:
            os.replace(path, service.switch)
        finally:
            path.unlink(missing_ok=True)
    finally:
        service.publish_lock.unlink()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--clone", required=True, type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("enable")
    commands.add_parser("disable")
    rb = commands.add_parser("rollback-pointer")
    rb.add_argument("request_id")
    rb.add_argument("expected_bundle")
    args = parser.parse_args()
    service = Broker(args.clone, gate=lambda: False, sandbox=lambda _pack: {})
    if args.action == "rollback-pointer":
        service.rollback_new_pilot(args.request_id, args.expected_bundle)
    else:
        set_switch(service, args.action == "enable")


if __name__ == "__main__":
    main()
