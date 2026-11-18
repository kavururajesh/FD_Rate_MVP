#!/usr/bin/env python3
"""
RBL Bank bulk FD rates (Rs 3 Cr and above)  ->  Excel      (same output layout as the HDFC / ICICI / SBI scripts)
=====================================================================================================================
Two PDFs, one per product (both permanent addresses that RBL overwrites when rates change):
    callable     https://webassets.rbl.bank.in/document/pdfs/callable-bulk-fd-rates.pdf        "Premature Withdrawal Allowed"
    non-callable https://webassets.rbl.bank.in/document/pdfs/non-callable-bulk-fd-rates.pdf    "Premature Withdrawal Not Allowed"
Each PDF is one grid: 23 tenor rows x 17 amount slabs. RBL prices two narrow slabs much lower on purpose (above 5.60-5.75 Cr and
above 10.60-10.75 Cr); they are kept exactly as published. The product is read from each PDF's own title, never assumed from the file name.

Run:   python -m src.scrapers.banks.rbl --out-dir out                 (downloads both PDFs)
       python -m src.scrapers.banks.rbl --pdf callable.pdf non-callable.pdf --out-dir out
Output: rbl_fd_rates_<date>.xlsx (Rates, Rate card, Run info) + the two PDFs as proof.
Amounts 'Rs.3 Cr to Rs.3.50 Cr' / 'Above Rs.3.50 Cr to Rs.4 Cr' are stored so that exactly 3.50 Cr gets the first slab (see pdf_grid.py).
"""
import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

from src.scrapers.common import pdf_grid as G

URLS = {"callable": "https://webassets.rbl.bank.in/document/pdfs/callable-bulk-fd-rates.pdf",
        "noncallable": "https://webassets.rbl.bank.in/document/pdfs/non-callable-bulk-fd-rates.pdf"}
EXPECT_ROWS, EXPECT_COLS = 20, 15            # sanity floor: today 23 x 17


def product_of(title: str):
    t = title.lower()
    if re.search(r"not\s+allowed|not\s+permitted|non[- ]*callable|without premature", t):
        return "noncallable"
    if re.search(r"allowed|permitted|callable|with premature", t):
        return "callable"
    return None


def read_pdf(data: bytes, source: str):
    """-> (rows for the Rates sheet, coverage lines, product, effective)"""
    grids = G.read_grids(data)
    cover, out = [], []
    if len(grids) != 1:
        return [], [f"{source}: expected ONE rate grid, found {len(grids)} - layout changed, nothing saved"], None, ""
    g = grids[0]
    prod, eff = product_of(g["title"]), G.find_effective(g["context"])
    bands = [G.parse_band(c) for c in g["columns"]]
    problems = list(g["problems"])
    if prod is None:
        problems.append(f"cannot tell callable / non-callable from the title '{g['title']}'")
    if any(b is None for b in bands):
        problems.append("unreadable amount slab header(s): " + ", ".join(repr(c) for c, b in zip(g["columns"], bands) if b is None))
    if len(g["rows"]) < EXPECT_ROWS or len(bands) < EXPECT_COLS:
        problems.append(f"only {len(g['rows'])} tenor rows x {len(bands)} slabs (expected at least {EXPECT_ROWS} x {EXPECT_COLS})")
    problems += G.band_checks(bands) + G.grid_checks(g["rows"])
    if problems:
        return [], [f"{source}: NOT SAVED - " + p for p in problems], prod, eff
    days, notes = G.tenor_days_list(g["rows"])
    for (tenor, vals), (_, lo, hi) in zip(g["rows"], days):
        for b, v in zip(bands, vals):
            if v is None:
                continue                                   # NA = not offered
            out.append(dict(source_id=f"rbl_{prod}", bank="RBL", product=prod, status="official_rate_table", effective=eff,
                            amount_band=b["label"], tenor_label=tenor, amount_min_cr=b["amount_min_cr"], amount_max_cr=b["amount_max_cr"],
                            tenor_min_days=lo, tenor_max_days=hi, rate_pct=v, source_url=source))
    cover.append(f"{prod}: {len(g['rows'])} tenor rows x {len(bands)} amount slabs = {len(out)} rates, effective {eff or 'NOT FOUND'} ('{g['title']}')")
    cover += [f"{prod}: {n}" for n in notes]
    return out, cover, prod, eff


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description="Read RBL bulk FD rate PDFs and save to Excel")
    ap.add_argument("--pdf", nargs="*", default=[], help="local PDF files instead of downloading")
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--headed", action="store_true", help="accepted for compatibility (no browser is needed)")
    ap.add_argument("--channel", default="", help="accepted for compatibility (no browser is needed)")
    a = ap.parse_args(argv)
    out_dir = Path(a.out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d")
    docs = []
    if a.pdf:
        docs = [(Path(f).read_bytes(), f) for f in a.pdf]
    else:
        for prod, url in URLS.items():
            print(f"Downloading {url} ...")
            try:
                data = G.http_get(url).content
            except Exception as e:
                print(f"  could not download: {str(e).splitlines()[0][:150]}"); continue
            (out_dir / f"rbl_{prod}_{stamp}.pdf").write_bytes(data)
            docs.append((data, url))
    rows, cover, seen = [], [], []
    for data, src in docs:
        r, c, prod, _ = read_pdf(data, src)
        rows += r; cover += c; seen.append(prod)
    missing = [p for p in URLS if p not in seen or not any(x["product"] == p for x in rows)]
    if missing:
        cover.append(f"MISSING product(s): {', '.join(missing)}")
    if len([p for p in seen if p]) != len(set(p for p in seen if p)):
        cover.append("Two PDFs have the same product in their titles - check the files")
    for line in cover:
        print("  " + line)
    if not rows:
        sys.exit("No rates saved. See the messages above.")
    df = pd.DataFrame(rows).drop_duplicates(["product", "amount_band", "tenor_label"], keep="first")
    info = [("Source", ", ".join(s for _, s in docs)), ("Run date", datetime.now().strftime("%d-%b-%Y %H:%M")),
            ("Effective dates", ", ".join(sorted(set(df.effective)))), ("Rows saved", len(df)),
            ("Amount rule", "amount_min_cr <= deposit < amount_max_cr; 'Above X' starts at X + 0.000001 Cr, 'to Y' ends at Y + 0.000001 Cr."),
            ("Tenor rule", "1 month = 30 days, 12/24/36/60 months = 1/2/3/5 years; 'less than X' ends one day before X.")] + [("Coverage check", c) for c in cover]
    xlsx = out_dir / f"rbl_fd_rates_{stamp}.xlsx"
    G.write_excel(xlsx, df, info)
    print(f"\nSaved {len(df)} rates  ->  {xlsx.resolve()}")
    return xlsx


if __name__ == "__main__":
    main()
