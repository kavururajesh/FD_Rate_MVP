"""Builds the three approved views from the dataset the person is looking at (live or raw). Nothing else is ever visible to a question.
All numbers come from src/domain/market.py, so a question and the dashboard can never disagree."""
from typing import Dict, Optional

import pandas as pd

from src.config import settings as S
from src.domain import market as M
from src.domain.buckets import amount_buckets

SCEN = {"scenario_id": "scenario_id", "amount": "amount_cr", "amount_band": "amount_band", "peers_varying_in_bucket": "peers_varying_in_bucket", "tenor_days": "tenor_days", "tenor_label": "tenor_label", "tenor_group": "tenor_group",
        "sb_rate": "sberbank_rate_pct", "sb_rank": "sberbank_rank", "ranked": "banks_ranked", "peer_count": "peer_count", "peer_median": "peer_median_pct",
        "peer_max": "peer_max_pct", "peer_min": "peer_min_pct", "best_peer_bank": "best_peer_bank", "position": "position",
        "gap_median_bps": "gap_to_median_bps", "gap_best_bps": "gap_to_best_bps", "bps_to_median": "bps_to_median", "bps_to_lead": "bps_to_lead",
        "severity": "severity", "cost_to_lead_lakh": "cost_to_lead_lakh"}
BANK = {"bank": "bank", "product": "product", "amount": "amount_cr", "amount_band": "amount_band", "tenor_days": "tenor_days", "tenor_label": "tenor_label", "rate": "rate_pct",
        "bucket_rate_min": "bucket_rate_min_pct", "bucket_rate_max": "bucket_rate_max_pct",
        "gap_bps": "gap_to_sberbank_bps", "rate_tier": "rate_tier", "match_quality": "match_quality", "freshness": "freshness", "days_old": "days_old",
        "effective": "effective", "product_note": "product_note"}
RATES = {"bank": "bank", "product": "product", "status": "status", "effective": "effective", "amt_label": "amt_label", "tenor_label": "tenor_label",
         "amt_lo": "amount_from_cr", "amt_hi": "amount_to_cr", "d_lo": "tenor_from_days", "d_hi": "tenor_to_days", "rate": "rate_pct"}


def _pick(df: pd.DataFrame, mapping: Dict[str, str]) -> pd.DataFrame:
    out = df.reindex(columns=list(mapping)).rename(columns=mapping)
    return out.replace([float("inf"), float("-inf")], pd.NA) if len(out) else out


class Tables(dict):
    """The three views, plus how to rebuild them with an exact amount a question asks about (so '12 Cr' is matched exactly)."""

    def __init__(self, views, rebuild=None):
        super().__init__(views)
        self.rebuild = rebuild


def build(df: pd.DataFrame, policy: str = "callable", statuses: Optional[list] = None, banks: Optional[list] = None,
          extra_amounts: Optional[list] = None) -> Dict[str, pd.DataFrame]:
    """{'scenarios','bank_rates','rates'} for one dataset. The bank column shows 'Sberbank' for the Sberbank series, like the market pages.
    Amounts: every fixed bucket at its representative amount, plus any exact amount a question asks about (extra_amounts)."""
    statuses = statuses or S.DEFAULT_STATUSES
    amounts = [b.rep for b in amount_buckets()] + [float(a) for a in (extra_amounts or [])]
    r = M.scenarios(df, amounts, S.MARKET_TENORS, statuses, policy, 0.0, banks)
    scen, rows = r["scen"], r["rows"]
    rates = df[df.status.isin(statuses or S.DEFAULT_STATUSES)] if "status" in df else df
    return Tables(dict(scenarios=_pick(scen, SCEN), bank_rates=_pick(rows, BANK), rates=_pick(rates, RATES)),
                  rebuild=lambda more: build(df, policy, statuses, banks, list(extra_amounts or []) + list(more)))


def known_banks(tables: Dict[str, pd.DataFrame]) -> list:
    b = tables["bank_rates"]
    return sorted(set(b.bank.dropna())) if len(b) else []
