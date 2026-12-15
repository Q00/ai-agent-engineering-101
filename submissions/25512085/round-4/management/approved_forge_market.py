"""Official restock state adapter used by the approved-forge worker."""
import json
import os
from pathlib import Path
import tempfile
import time
import urllib.request

from approved_forge import canonical, quiet


RESTOCK_URL = "https://market.ourolabs.ai/api/restock"


def fetch_market(fetch=urllib.request.urlopen):
    with fetch(RESTOCK_URL, timeout=4) as response:
        if response.status != 200 or response.geturl() != RESTOCK_URL:
            raise ValueError("unexpected restock response")
        raw = response.read(8193)
    if len(raw) > 8192:
        raise ValueError("restock response too large")
    pairs = json.loads(raw, object_pairs_hook=list)
    market = dict(pairs)
    if (not all(isinstance(pair, tuple) for pair in pairs) or len(pairs) != len(market)
            or type(market.get("open")) is not bool):
        raise ValueError("invalid restock object")
    return market


def refresh_restock(path, *, fetch=urllib.request.urlopen, clock=time.time, pause=time.sleep):
    """True/False for a written snapshot; None for a failed write."""
    path = Path(path)
    status = {"open": True}
    try:
        market = fetch_market(fetch)
        if quiet(False, 90, {}, market, clock()):
            status = {field: market[field] for field in ("open", "now", "opens_at")}
    except (OSError, TypeError, ValueError):
        pass
    staged = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".restock-", delete=False) as out:
            staged = Path(out.name)
            out.write(canonical(status))
            out.flush()
            os.fsync(out.fileno())
        for attempt in range(3):
            try:
                os.replace(staged, path)
                break
            except PermissionError as exc:
                if getattr(exc, "winerror", None) != 5:
                    raise
                if attempt == 2:
                    return None
                pause(0.1 * (attempt + 1))
    except OSError:
        return None
    finally:
        if staged is not None:
            try:
                staged.unlink(missing_ok=True)
            except OSError:
                pass
    return status["open"] is False
