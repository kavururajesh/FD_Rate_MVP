"""Fixed deposit-amount buckets for dashboards and comparisons (config/amount_buckets.yaml).

Why fixed buckets: banks cut deposit amounts differently (HDFC Rs 5-10 Cr, Axis Rs 5-7.5 and Rs 7.5-10 Cr ...). Cutting a common grid at
every bank's boundary is exact but produces dozens of tiny ranges. Instead, every view uses a few business-meaningful buckets
(< 3, 3-5, 5-10, 10-25, 25-50, 50-100, 100+ Cr) and each bucket has a REPRESENTATIVE deposit amount.

How a bank is compared in a bucket - never averaged, never the highest of several slabs:
  * value  = the bank's EXACT published rate for a deposit of the representative amount (its original slab that contains it);
  * range  = every distinct rate the bank publishes for amounts inside the bucket; if there is more than one, the bucket is flagged
             "varies" and the minimum-maximum is shown next to the value.
A specific amount (e.g. Rs 12 Cr typed or asked) is always matched EXACTLY against each bank's original slabs - not via a bucket.
The original slabs and exact rates are kept unchanged in the backend (standard data, atomic grid, exports)."""
import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable, List, Optional, Tuple

import yaml

from src.config import settings as S

EPS_CR = 0.01            # Rs 1 lakh: a bank slab must overlap a bucket by more than this to count ("up to 25 Cr" encoded as 25.000000001)
DEFAULT = [(0, 3, 2), (3, 5, 4), (5, 10, 7.5), (10, 25, 15), (25, 50, 35), (50, 100, 75), (100, math.inf, 150)]


@dataclass(frozen=True)
class Bucket:
    lo: float                    # included, Rs crore
    hi: float                    # excluded, Rs crore (math.inf = and above)
    rep: float                   # representative deposit amount, strictly inside the bucket

    @property
    def label(self) -> str:
        if math.isinf(self.hi):
            return f"₹{self.lo:g} Cr+"
        if self.lo == 0:
            return f"< ₹{self.hi:g} Cr"
        return f"₹{self.lo:g}–{self.hi:g} Cr"

    @property
    def probe(self) -> float:        # the amount each bank's rate is read at
        return self.rep

    def contains(self, amount: float) -> bool:
        return self.lo <= amount < self.hi


@lru_cache(maxsize=4)
def _load(path: str) -> Tuple[Bucket, ...]:
    try:
        raw = (yaml.safe_load(open(path, encoding="utf-8")) or {}).get("buckets") or []
        rows = [(float(b["from"]), math.inf if b.get("to") in (None, "") else float(b["to"]), float(b["at"])) for b in raw]
    except FileNotFoundError:
        rows = DEFAULT
    out = tuple(Bucket(lo, hi, rep) for lo, hi, rep in sorted(rows))
    for a, b in zip(out, out[1:]):
        if a.hi != b.lo:
            raise ValueError(f"amount buckets must be contiguous: {a.label} is followed by {b.label}")
    for b in out:
        if not b.lo < b.rep < b.hi:
            raise ValueError(f"representative amount {b.rep:g} Cr must be strictly inside {b.label}")
    return out


def amount_buckets(df=None, statuses: Optional[Iterable[str]] = None) -> List[Bucket]:
    """The fixed dashboard buckets (the same for every data set, so views stay comparable over time)."""
    return list(_load(str(S.AMOUNT_BUCKETS_FILE)))


def bucket_for(buckets: List[Bucket], amount: float) -> Optional[Bucket]:
    """The bucket an amount falls in (lo <= amount < hi)."""
    if not buckets:
        return None
    return next((k for k in buckets if k.contains(amount)), buckets[0] if amount < buckets[0].lo else buckets[-1])


def label_for(amount: float, buckets: Optional[List[Bucket]] = None) -> str:
    """'₹5–10 Cr' when `amount` is a bucket's representative amount, otherwise the exact amount ('₹12 Cr')."""
    k = next((b for b in (buckets or amount_buckets()) if b.rep == amount), None)
    return k.label if k else f"₹{amount:g} Cr"


def rates_in_bucket(lo, hi, rates, bucket: Bucket) -> List[float]:
    """Distinct rates of the slabs (lo/hi/rates arrays, already filtered to one bank and tenor) that overlap the bucket by more than
    Rs 1 lakh - i.e. every rate the bank publishes for some amount inside the bucket."""
    top = 1e12 if math.isinf(bucket.hi) else bucket.hi
    return sorted({round(float(r), 4) for a, b, r in zip(lo, hi, rates) if min(float(b), top) - max(float(a), bucket.lo) > EPS_CR})
