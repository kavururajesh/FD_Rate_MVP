"""Bank link check (optional add-on): is every bank page in config/banks.yaml reachable right now?

Self-contained so it can be removed later: delete this file and web/src/components/LinkCheck.jsx, or set LINK_CHECK=false in .env.
Read-only: one polite GET per URL (one request at a time per website), TLS verification always on, no bot-detection workarounds.
A site that refuses automated requests (401/403/429) is reported as such - it is reachable, but cannot be checked from here.
"""
import asyncio
import time
from collections import defaultdict
from datetime import datetime
from typing import Dict, List
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends

from src.api.security import require_viewer
from src.config import settings as S
from src.tools.sources import _flatten, _yaml

router = APIRouter(prefix="/api/links", dependencies=[Depends(require_viewer)])

TIMEOUT_S = 20
WORKERS = 6
HEADERS = {"User-Agent": "FD-Rate-LinkCheck/1.0 (internal source monitor)", "Accept": "text/html,application/pdf,*/*"}
VERDICTS = {"ok": "Working", "blocked": "Reachable - site refuses automated checks", "broken": "Broken link", "down": "Not reachable"}


def targets() -> List[Dict]:
    """Every enabled bank source URL (plus the permanent page a PDF is discovered from), one row per distinct URL."""
    seen, out = set(), []
    for d in _flatten(_yaml(S.BANKS_FILE)):
        if not d.get("enabled", True):
            continue
        for url, what in ((d.get("url"), "rate source"), (d.get("discover_from"), "page the current PDF is found on")):
            if url and url.startswith("http") and url not in seen:
                seen.add(url)
                out.append(dict(bank=d.get("bank", ""), source=d.get("id", ""), product=d.get("product", ""), what=what, url=url))
    return out


def _verdict(code: int) -> str:
    if 200 <= code < 400:
        return "ok"
    if code in (401, 403, 429):
        return "blocked"
    return "broken"


async def _once(client: httpx.AsyncClient, url: str):
    try:
        async with client.stream("GET", url) as r:                 # headers only - the page / PDF body is not downloaded
            return r.status_code, str(r.url), _verdict(r.status_code), f"HTTP {r.status_code}"
    except httpx.TimeoutException:
        return None, "", "down", f"No answer within {TIMEOUT_S} s"
    except httpx.ConnectError as e:
        m = str(e)
        if "getaddrinfo" in m or "Name or service not known" in m or "nodename nor servname" in m:
            return None, "", "down", "Website address not found from this network (DNS)"
        if "CERTIFICATE" in m.upper():
            return None, "", "down", "Security certificate problem"
        return None, "", "down", "Could not connect (site down or refusing connections)"
    except httpx.HTTPError as e:
        return None, "", "down", type(e).__name__


async def _check(client: httpx.AsyncClient, t: Dict, host_lock: asyncio.Lock, slots: asyncio.Semaphore) -> Dict:
    async with slots, host_lock:                                   # politeness: one request at a time per website
        t0 = time.perf_counter()
        code, final, v, detail = await _once(client, t["url"])
        if v == "down" and "DNS" not in detail:                    # one retry for a dropped connection or timeout
            await asyncio.sleep(1)
            code, final, v, detail = await _once(client, t["url"])
        ms = int((time.perf_counter() - t0) * 1000)
    return dict(t, status=v, verdict=VERDICTS[v], code=code, detail=detail, ms=ms,
                redirected_to=final if final and final.rstrip("/") != t["url"].rstrip("/") else "")


async def check_all() -> Dict:
    ts = targets()
    locks = defaultdict(asyncio.Lock)
    slots = asyncio.Semaphore(WORKERS)
    async with httpx.AsyncClient(timeout=TIMEOUT_S, follow_redirects=True, headers=HEADERS, verify=True) as client:
        rows = await asyncio.gather(*[_check(client, t, locks[urlparse(t["url"]).netloc], slots) for t in ts])
    order = {"broken": 0, "down": 1, "blocked": 2, "ok": 3}
    rows.sort(key=lambda r: (order[r["status"]], r["bank"], r["source"]))
    counts = {k: sum(r["status"] == k for r in rows) for k in VERDICTS}
    return dict(checked_at=datetime.now().isoformat(timespec="seconds"), total=len(rows), counts=counts, labels=VERDICTS, rows=rows)


@router.get("/targets")
def list_targets():
    return dict(total=len(targets()), rows=targets())


@router.post("/check")
async def check():
    return await check_all()
