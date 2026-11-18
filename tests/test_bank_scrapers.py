"""ICICI, RBL and IDFC FIRST scrapers on the real bank documents of 13/14-Nov-2026 (tests/fixtures/scrapers). Values below were checked
cell by cell against the bank pages with an independent parser before they were written here."""
from pathlib import Path

import pandas as pd
import pytest

from src.domain.parsing import parse_tenor as generic_tenor
from src.scrapers.banks import icici, idfc, rbl
from src.scrapers.common import pdf_grid
from src.scrapers import adapter

FIX = Path(__file__).parent / "fixtures" / "scrapers"


# ---------------------------------------------------------------- ICICI: side-by-side table, tenor in the MIDDLE column
def _icici(name):
    tables, _ = icici.tables_from_html((FIX / name).read_text(encoding="utf-8"))
    rows, _ = icici.table_rows(tables)
    return pd.DataFrame(icici.to_rows("5 - < 5.10 Cr.", "callable", rows, "2026-11-13", "x"))


def test_icici_columns_follow_their_headers_not_their_position():
    df = _icici("icici_table_5_to_5.10cr_2026-11-13.html")
    one = lambda t, p, c: df[(df.tenor_label == t) & (df["product"] == p) & (df.citizen == c)].rate_pct.tolist()
    assert one("151 to 184 Days", "callable", "general") == [4.00]          # WITH premature withdrawal = left of the tenor
    assert one("151 to 184 Days", "noncallable", "general") == [6.00]       # WITHOUT = right of the tenor
    assert one("5 Years 1 Day to 10 Years", "callable", "senior") == [7.10]
    assert one("5 Years 1 Day to 10 Years", "noncallable", "general") == [6.95]   # the last row has a non-callable rate too
    assert len(df) == 60 and set(df.groupby("tenor_label").size()) == {4}


def test_icici_single_product_tab_below_3_cr():
    tables, _ = icici.tables_from_html((FIX / "icici_table_below_3cr_2026-11-13.html").read_text(encoding="utf-8"))
    rows, _ = icici.table_rows(tables)
    df = pd.DataFrame(icici.to_rows("Less than ₹3 Cr.", "callable", rows, "", "x"))
    assert set(df["product"]) == {"callable"} and len(df) == 20
    assert df[(df.tenor_label == "7 to 45 Days") & (df.citizen == "general")].rate_pct.tolist() == [2.75]


def test_icici_text_fallback_reads_side_by_side_and_refuses_what_does_not_add_up():
    text = ("Less than ₹3 Cr.\n3 - < 5 Cr.\nWith premature withdrawal facility\nTenure\nWithout premature withdrawal facility\n"
            "General citizen\nSenior citizen\nGeneral citizen\nSenior citizen\n"
            "6.25%\n6.25%\n151 to 184 Days\n6.75%\n6.75%\n6.25%\n6.25%\n185 to 270 Days\n6.8%\nHIGHEST\n6.8%\nFD with premature withdrawal option")
    rows, _ = icici.region_rows(text)
    assert rows[0] == ("151 to 184 Days", {"callable_general": 6.25, "callable_senior": 6.25, "noncallable_general": 6.75, "noncallable_senior": 6.75})
    assert rows[1][1]["noncallable_general"] == 6.8
    broken = text.replace("6.8%\nHIGHEST\n6.8%\n", "6.8%\n")                 # one rate missing -> refuse, never shift
    assert icici.region_rows(broken)[0] == []


# ---------------------------------------------------------------- RBL
@pytest.mark.parametrize("fname, prod", [("rbl_callable_2026-11-13.pdf", "callable"), ("rbl_noncallable_2026-11-13.pdf", "noncallable")])
def test_rbl_pdf_full_grid(fname, prod):
    rows, cover, p, eff = rbl.read_pdf((FIX / fname).read_bytes(), fname)
    assert p == prod and eff == "2026-11-13" and len(rows) == 23 * 17 and not any("NOT SAVED" in c for c in cover)
    df = pd.DataFrame(rows)
    pick = lambda amt, day: df[(df.amount_min_cr <= amt) & (amt < df.amount_max_cr) & (df.tenor_min_days <= day) & (day <= df.tenor_max_days)].rate_pct.tolist()
    if prod == "callable":
        assert pick(5.60, 30) == [4.90] and pick(5.65, 30) == [3.50] and pick(5.75, 30) == [3.50] and pick(5.76, 30) == [4.90]   # trap slab edges
        assert pick(3.50, 400) == [7.35] and pick(200, 100) == [7.10] and pick(500, 1900) == [6.90]
    else:
        assert pick(5.65, 30) == [4.95] and pick(10, 400) == [7.50]
    assert df.groupby("amount_band").size().nunique() == 1


# ---------------------------------------------------------------- IDFC FIRST
def test_idfc_four_tables_by_product():
    rows, cover, eff = idfc.read_pdf((FIX / "idfc_3cr_and_above_2026-04-30.pdf").read_bytes(), "x")
    df = pd.DataFrame(rows)
    assert eff == "2026-04-30" and len(df) == 468 and not any("NOT SAVED" in c for c in cover)
    assert df.groupby("product").size().to_dict() == {"callable": 234, "noncallable": 234}
    pick = lambda prod, amt, day: df[(df["product"] == prod) & (df.amount_min_cr <= amt) & (amt < df.amount_max_cr)
                                     & (df.tenor_min_days <= day) & (day <= df.tenor_max_days)].rate_pct.tolist()
    assert pick("noncallable", 10, 380) == [7.45] and pick("callable", 10, 380) == [6.85]
    assert pick("callable", 27.6, 100) == [4.75] and pick("callable", 27.8, 100) == [6.50]               # the 27.50-27.75 Cr slab
    assert pick("noncallable", 27.50, 100) == [6.90] and pick("noncallable", 1000, 3000) == [7.00]
    assert pick("callable", 5, 1095) == [6.50] and pick("callable", 5, 1096) == [6.50]                    # '3 years - 5 years' starts on day 1096


# ---------------------------------------------------------------- shared rules
@pytest.mark.parametrize("label, lo, hi", [
    ("Rs.3 Cr to Rs. 3.50 Cr", 3, 3.5 + 1e-6), ("Above Rs.3.50 Cr to Rs. 4 Cr", 3.5 + 1e-6, 4 + 1e-6), ("Above Rs. 225 Cr", 225 + 1e-6, 1e9),
    ("FD Rates** (Rs. 3 crore – 5 crore)", 3, 5 + 1e-6), ("FD Rates** (> Rs. 27.50 crs. <= 27.75 crs.)", 27.5 + 1e-6, 27.75 + 1e-6),
    ("FD Rates** (> Rs. 750 crs)", 750 + 1e-6, 1e9)])
def test_pdf_slab_edges(label, lo, hi):
    b = pdf_grid.parse_band(label)
    assert b["amount_min_cr"] == pytest.approx(lo, abs=1e-12) and b["amount_max_cr"] == pytest.approx(hi, abs=1e-12)


@pytest.mark.parametrize("label, days", [("36 M 1D to less than 60 M", (1096, 1824)), ("546 days to 24 months", (546, 730)),
                                         ("500 days", (500, 500)), ("5 Year 1 Day - 8 Years", (1826, 2920)), ("15 days to 22days", (15, 22))])
def test_pdf_tenors(label, days):
    assert pdf_grid.parse_tenor(label) == days


def test_generic_reader_honours_less_than():
    assert generic_tenor("36 M 1D to less than 60 M") == (1096, 1824)
    assert generic_tenor("211 days to less than 1 year") == (211, 364)


def test_new_scrapers_are_wired_into_the_live_config():
    from src.config import settings as S
    from src.tools.sources import load_sources
    by = {s.id: s for s in load_sources(S.BANKS_FILE)}
    assert {"rbl", "idfc"} <= set(adapter.NAMES)
    assert by["rbl_callable"].scraper == "rbl" and by["idfc_noncallable"].scraper == "idfc"
    assert by["idfc_callable"].status == "stale"
