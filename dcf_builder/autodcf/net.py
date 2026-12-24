"""Cached HTTP fetches, so a backtest re-runs offline once data is downloaded."""
import hashlib
import os
import pathlib
import time
import urllib.error
import urllib.request

CACHE = pathlib.Path(os.environ.get("AUTODCF_CACHE", pathlib.Path.home() / ".cache" / "autodcf"))
# The SEC asks automated clients to identify themselves. Set AUTODCF_USER_AGENT to do so.
USER_AGENT = os.environ.get("AUTODCF_USER_AGENT", "autodcf/0.1 (research client)")


def get(url: str, pause: float = 0.15) -> bytes:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / hashlib.sha256(url.encode()).hexdigest()
    if path.exists():
        return path.read_bytes()
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503) or attempt == 3:
                raise
            time.sleep(2 ** (attempt + 1))
        except (urllib.error.URLError, TimeoutError, ConnectionError):   # FRED drops some requests
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
    time.sleep(pause)
    return data
