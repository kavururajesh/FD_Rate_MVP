"""MVP additions: the all-banks comparison chart and the optional bank link check (no network needed)."""
import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from src.api import links_api
from src.api.routes import create_app


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app())


def test_all_banks_chart_has_every_bank_with_sberbank_first(client):
    ch = client.get("/api/market/pricing", params=dict(mode="raw", amount=15)).json()["charts"]["detail"]
    names = [s["name"] for s in ch["series"]]
    assert ch["kind"] == "line" and ch["title"].startswith("All banks by period") and names[0] == "Sberbank corporate" and len(names) >= 3
    assert all(len(s["values"]) == len(ch["x"]) for s in ch["series"]) and {"89d", "90d", "91d"} <= set(ch["x"])
    assert ch["facts"] and "periods" in ch["facts"][-1]
    one = client.get("/api/market/pricing", params=dict(mode="raw", amount=15, banks="HDFC")).json()["charts"]["detail"]
    assert [s["name"] for s in one["series"]] == ["Sberbank corporate", "HDFC"]          # follows the "Banks to compare" filter


def test_link_check_lists_every_enabled_bank_page():
    rows = links_api.targets()
    assert len(rows) >= 10 and all(r["url"].startswith("http") for r in rows)
    assert len({r["url"] for r in rows}) == len(rows)                                        # each page checked once
    assert "Sberbank" in {r["bank"] for r in rows}


def test_link_check_verdicts(monkeypatch):
    codes = {"https://a.test/ok": 200, "https://a.test/gone": 404, "https://b.test/blocked": 403}
    monkeypatch.setattr(links_api, "targets", lambda: [dict(bank="X", source=u, product="", what="rate source", url=u) for u in [*codes, "https://c.test/down"]])

    def handler(req):
        u = str(req.url)
        if u.startswith("https://c.test"):
            raise httpx.ConnectError("[Errno 11004] getaddrinfo failed", request=req)
        return httpx.Response(codes[u])
    real = httpx.AsyncClient
    monkeypatch.setattr(links_api.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **{k: v for k, v in kw.items() if k != "verify"}))
    r = asyncio.run(links_api.check_all())
    assert r["counts"] == dict(ok=1, blocked=1, broken=1, down=1)
    down = next(x for x in r["rows"] if x["status"] == "down")
    assert "DNS" in down["detail"]


def test_link_check_is_an_optional_endpoint(client):
    assert client.get("/api/meta", params=dict(mode="raw")).json()["link_check"] is True
    r = client.get("/api/links/targets")                                                    # no network: lists the pages only
    assert r.status_code == 200 and r.json()["total"] == len(links_api.targets())


def test_sberbank_pricing_matches_the_reference_workbook_sheet1(client):
    """Sheet1 of the reference workbook: 31-90d pricing by size, the small-balance weak spot, the Rs100Cr+ drop, the 91-day turning point."""
    d = client.get("/api/market/pricing", params=dict(mode="raw", amount=4, tenor=90)).json()["charts"]
    size = d["by_size"]
    assert size["series"][0]["values"] == [0.75, 6.0, 6.0, 7.0, 7.7, 8.25, 8.5]           # 31-90 days, < Rs3 Cr ... Rs100 Cr+
    assert "7.75 percentage points" in size["facts"][0]
    curves = {s["name"]: dict(zip(d["size_curves"]["x"], s["values"])) for s in d["size_curves"]["series"]}
    small, big = curves["Sberbank < ₹3 Cr"], curves["Sberbank ₹100 Cr+"]
    assert small["120d"] == 5.0 and small["210d"] == 1.25                                    # 91-180d 5%, 181-240d only 1.25%
    assert big["240d"] == 8.5 and big["270d"] == 4.5 and big["1y"] == 4.0                     # Rs100Cr+: 8.5% to 240d, then 4.5%, then 4%
    assert {"89d", "90d", "91d"} <= set(d["detail"]["x"])                                     # the 89-90-91 day boundary is visible
    assert "loses the lead at 91d" in d["detail"]["facts"][0] and "RBL" in d["detail"]["facts"][0]
