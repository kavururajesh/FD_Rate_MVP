"""The one HTTPS download helper used by every scraper, the source agent and the connection check.

Corporate networks re-sign HTTPS with their own CA, which Python's certificate bundle does not trust. When that happens the
request is retried with the operating-system certificate store (truststore) - the same store Edge trusts.
Certificate verification is never switched off."""
import importlib.util
import ssl
import time
from typing import Dict, Optional

import requests
from requests.adapters import HTTPAdapter

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"


class _OSTrustAdapter(HTTPAdapter):
    def init_poolmanager(self, *a, **k):
        import truststore
        k["ssl_context"] = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        super().init_poolmanager(*a, **k)


def fetch(url: str, timeout: float = 60, headers: Optional[Dict[str, str]] = None, stream: bool = False) -> requests.Response:
    """One GET (no status check). On a certificate error, one retry through the operating-system certificate store."""
    hdr = {"User-Agent": UA, "Accept-Language": "en-IN,en;q=0.9", **(headers or {})}
    try:
        return requests.get(url, headers=hdr, timeout=timeout, stream=stream)
    except requests.exceptions.SSLError:
        if importlib.util.find_spec("truststore") is None:
            raise RuntimeError("certificate problem behind the corporate proxy: run  pip install truststore  "
                               "(uses the Windows certificate store), or set REQUESTS_CA_BUNDLE to the bank's CA file")
        session = requests.Session()
        session.mount("https://", _OSTrustAdapter())
        return session.get(url, headers=hdr, timeout=timeout, stream=stream)


def get(url: str, timeout: float = 60, tries: int = 2, headers: Optional[Dict[str, str]] = None) -> requests.Response:
    """GET that must succeed: HTTP errors raise; a temporary problem (network, 429, 5xx) gets one quiet retry."""
    last = None
    for attempt in range(tries):
        try:
            r = fetch(url, timeout, headers)
            if r.status_code >= 500 or r.status_code == 429:
                raise requests.HTTPError(f"HTTP {r.status_code}")
            r.raise_for_status()
            return r
        except Exception as e:
            last = e
            if attempt + 1 < tries:
                time.sleep(2)
    raise last
