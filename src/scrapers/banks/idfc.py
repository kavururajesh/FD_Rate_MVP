#!/usr/bin/env python3
"""
IDFC FIRST Bank deposit rates, Rs 3 crore and above  ->  Excel      (same output layout as the other scrapers)
================================================================================================================
One PDF with four tables (8 pages):
    (I)   premature withdrawal NOT permitted, Rs 3 - 27.50 Cr   -> noncallable, 4 slabs
    (II)  premature withdrawal permitted,     Rs 3 - 27.50 Cr   -> callable,    4 slabs
    (III) premature withdrawal NOT permitted, above Rs 27.50 Cr -> noncallable, 10 slabs
    (IV)  premature withdrawal permitted,     above Rs 27.50 Cr -> callable,    10 slabs
The product of each table is read from its own title ("... is NOT permitted" / "... is permitted"). IDFC no longer publishes bulk rates on its
rate page ("please visit the nearest branch"), so the newest public PDF is the one below, effective 30-Apr-2026 - the app marks it stale.

Run:   python -m src.scrapers.banks.idfc --out-dir out
       python -m src.scrapers.banks.idfc --pdf Interest-rates-on-deposits-Rs-3-crs-and-above.pdf --out-dir out
Output: idfc_fd_rates_<date>.xlsx (Rates, Rate card, Run info) + the PDF as proof.
"""
import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

from src.scrapers.common import pdf_grid as G

URL = "https://www.idfcfirst.bank.in/content/dam/idfcfirstbank/interest-rate/Interest-rates-on-deposits-Rs-3-crs-and-above-wef-30042026.pdf"
EXPECT = 4                                    # tables


def product_of(title: str):
    t = title.lower()
    if re.search(r"is\s+not\s+permitted|not\s+allowed|non[- ]*callable", t):
        return "noncallable"
    if re.search(r"is\s+permitted|allowed|callable", t):
        return "callable"
    return None


def read_pdf(data: bytes, source: str):
    grids = G.read_grids(data)
    eff = G.find_effective(grids[0]["context"]) if grids else ""
    rows, cover, problems = [], [], []
    if len(grids) != EXPECT:
        problems.append(f"expected {EXPECT} rate tables, found {len(grids)} - layout changed")
    all_bands = {"callable": [], "noncallable": []}
    for g in grids:
        prod = product_of(g["title"])
        bands = [G.parse_band(c) for c in g["columns"]]
        p = list(g["problems"])
        if prod is None:
            p.append(f"page {g['page']}: cannot tell callable / non-callable from the title '{g['title']}'")
        if any(b is None for b in bands):
            p.append(f"page {g['page']}: unreadable amount slab header(s): " + ", ".join(repr(c) for c, b in zip(g["columns"], bands) if b is None))
        p += [f"page {g['page']}: {x}" for x in G.band_checks(bands) + G.grid_checks(g["rows"])]
        if p:
            problems += p
            continue
        all_bands[prod] += bands
        days, notes = G.tenor_days_list(g["rows"])
        n = 0
        for (tenor, vals), (_, lo, hi) in zip(g["rows"], days):
            for b, v in zip(bands, vals):
                if v is None:
                    continue
                rows.append(dict(source_id=f"idfc_{prod}", bank="IDFC FIRST", product=prod, status="official_rate_table", effective=eff,
                                 amount_band=b["label"], tenor_label=tenor, amount_min_cr=b["amount_min_cr"], amount_max_cr=b["amount_max_cr"],
                                 tenor_min_days=lo, tenor_max_days=hi, rate_pct=v, source_url=source))
                n += 1
        cover.append(f"page {g['page']} {prod}: {len(g['rows'])} tenor rows x {len(bands)} slabs = {n} rates ('{g['title'][:90]}')")
        cover += [f"page {g['page']} {prod}: {x}" for x in notes]
    for prod, bands in all_bands.items():                  # the two tables of one product must join at 27.50 Cr
        bands = sorted(bands, key=lambda b: b["amount_min_cr"])
        problems += [f"{prod}: {x}" for x in G.band_checks(bands)]
        if not bands:
            problems.append(f"{prod}: no table read")
    if problems:
        return [], cover + ["NOT SAVED - " + p for p in problems], eff
    return rows, cover, eff


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description="Read the IDFC FIRST Rs 3 Cr+ deposit rate PDF and save to Excel")
    ap.add_argument("--url", default=URL)
    ap.add_argument("--pdf", default="", help="local PDF file instead of downloading")
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--headed", action="store_true", help="accepted for compatibility (no browser is needed)")
    ap.add_argument("--channel", default="", help="accepted for compatibility (no browser is needed)")
    a = ap.parse_args(argv)
    out_dir = Path(a.out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d")
    if a.pdf:
        data, src = Path(a.pdf).read_bytes(), a.pdf
    else:
        print(f"Downloading {a.url} ...")
        data, src = G.http_get(a.url).content, a.url
        (out_dir / f"idfc_rates_{stamp}.pdf").write_bytes(data)
    rows, cover, eff = read_pdf(data, src)
    for line in cover:
        print("  " + line)
    if not rows:
        sys.exit("No rates saved. See the messages above.")
    df = pd.DataFrame(rows).drop_duplicates(["product", "amount_band", "tenor_label"], keep="first")
    df = df.sort_values(["product", "amount_min_cr", "tenor_min_days"], kind="stable").reset_index(drop=True)
    info = [("Source", src), ("Run date", datetime.now().strftime("%d-%b-%Y %H:%M")), ("Effective date", eff or "NOT FOUND"), ("Rows saved", len(df)),
            ("Note", "IDFC FIRST does not publish newer bulk rates on its rate page (it asks customers to visit a branch); this sheet is the newest public one."),
            ("Amount rule", "amount_min_cr <= deposit < amount_max_cr; '> X' starts at X + 0.000001 Cr, '<= Y' / 'to Y' ends at Y + 0.000001 Cr."),
            ("Tenor rule", "1 month = 30 days, 1 year = 365 days; a row starting on the last day of the previous row starts the next day.")] + [("Coverage check", c) for c in cover]
    xlsx = out_dir / f"idfc_fd_rates_{stamp}.xlsx"
    G.write_excel(xlsx, df, info)
    print(f"\nSaved {len(df)} rates  ->  {xlsx.resolve()}")
    return xlsx


if __name__ == "__main__":
    main()
