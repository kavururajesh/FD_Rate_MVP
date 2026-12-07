"""Connection check before a refresh: can this computer reach every bank page? Plain-English result per bank, no browser needed.
HDFC (and some other sites) refuse traffic that leaves through a foreign VPN exit: that shows up here as 'blocked'."""
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse
from typing import Dict, List

from src.config import settings as S
from src.scrapers.common import http
from src.tools.sources import load_sources

HINTS = {403: "The bank refused this connection (403). HDFC does this for VPN exits outside India: switch to the office network (no VPN) and try again.",
         404: "Page not found (404). The bank may have moved or renamed the page - ask for the current link.",
         429: "Too many requests (429). Wait a few minutes and try again.",
         503: "The bank site is temporarily unavailable (503). Try again later."}


def _get(url):
    return http.fetch(url, timeout=25, headers={"User-Agent": S.USER_AGENT, "Accept": "text/html,application/pdf,*/*"}, stream=True)


def check_one(src) -> Dict:
    try:
        r = _get(src.url)
        code = r.status_code
        r.close()
        ok = code < 400
        msg = "Reachable" if ok else HINTS.get(code, f"The bank answered with an error ({code}).")
        return dict(id=src.id, bank=src.bank, product=src.product, url=src.url, ok=ok, code=code, message=msg)
    except Exception as e:
        return dict(id=src.id, bank=src.bank, product=src.product, url=src.url, ok=False, code=0,
                    message=("Cannot connect: check the network or VPN. " + str(e).splitlines()[0][:140]))


def check_all() -> List[Dict]:
    srcs = load_sources(S.BANKS_FILE)
    seen, uniq = set(), []
    for s in srcs:                                                         # one check per page (ICICI / SBI / IDFC feed several sources)
        if s.url not in seen:
            seen.add(s.url)
            uniq.append(s)
    by_host: Dict[str, list] = {}
    for s in uniq:  # one request at a time per bank website (Bank of Baroda has two pages): a burst on one host is what gets connections reset
        by_host.setdefault(urlparse(s.url).hostname or s.url, []).append(s)

    def run_host(group):
        res = []
        for i, s in enumerate(group):
            if i:
                time.sleep(1.0)
            res.append(check_one(s))
        return res

    with ThreadPoolExecutor(max_workers=6) as ex:
        done = {r["url"]: r for grp in ex.map(run_host, by_host.values()) for r in grp}
    return [done[s.url] for s in uniq]
