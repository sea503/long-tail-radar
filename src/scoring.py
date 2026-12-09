"""Scoring for the Long-Tail Breakout Radar.

Implements docs/scoring-spec.md on live CoinGecko Solana onchain data.
Every input comes from a CoinGecko response; every component returns the
raw figures it used so the output can cite them. No invented numbers.

Pipeline shape:
  1. build_candidates() merges trending / new / top-volume pool lists
     into one record per base token (best pool = highest reserve).
  2. prelim_score() ranks candidates on pool-only components so we know
     which tokens deserve a (per-token) token-info call.
  3. final_score() adds holder-structure and safety components from
     token info, applies hard safety filters, and produces the ranking.

Data by CoinGecko API.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone

# Base tokens that are majors / stables / wrapped assets, not long-tail.
MAJOR_SYMBOLS = {
    "SOL", "WSOL", "USDC", "USDT", "WBTC", "WETH", "ETH", "BTC", "DAI",
    "PYUSD", "STSOL", "MSOL", "JITOSOL", "BSOL", "USDS", "USD1",
}

MIN_RESERVE_USD = 1_000.0       # hard filter: below this the book is a trap
MIN_GT_SCORE = 15.0             # hard filter when gt_score is available

WEIGHTS = {
    "volume_spike": 0.30,
    "liquidity": 0.20,
    "holder_structure": 0.20,
    "safety": 0.15,
    "momentum_persistence": 0.15,
}
PRELIM_WEIGHTS = {  # pool-only components, renormalised
    "volume_spike": 0.45,
    "liquidity": 0.30,
    "momentum_persistence": 0.25,
}


def _f(value, default=None):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _pct_rank(values: list[float], x: float) -> float:
    """Percentile rank (0-100) of x within values; ties share the mean rank."""
    if not values:
        return 50.0
    below = sum(1 for v in values if v < x)
    equal = sum(1 for v in values if v == x)
    return 100.0 * (below + 0.5 * equal) / len(values)


def _clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


# ---------------------------------------------------------------------------
# Candidate construction
# ---------------------------------------------------------------------------

def _pool_to_candidate(pool: dict, included: dict, source: str) -> dict | None:
    attrs = pool.get("attributes", {})
    rel = pool.get("relationships", {})
    base_id = rel.get("base_token", {}).get("data", {}).get("id", "")
    token_address = base_id.split("_", 1)[-1] if "_" in base_id else base_id
    if not token_address:
        return None
    token_attrs = included.get(base_id, {})
    symbol = token_attrs.get("symbol") or ""
    vol = attrs.get("volume_usd", {}) or {}
    chg = attrs.get("price_change_percentage", {}) or {}
    tx = (attrs.get("transactions", {}) or {}).get("h24", {}) or {}
    created = attrs.get("pool_created_at")
    age_hours = None
    if created:
        try:
            dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
            age_hours = (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0
        except ValueError:
            pass
    return {
        "token_address": token_address,
        "symbol": symbol,
        "name": token_attrs.get("name") or attrs.get("name", "").split(" / ")[0],
        "pool_address": attrs.get("address"),
        "pool_name": attrs.get("name"),
        "sources": [source],
        "price_usd": _f(attrs.get("base_token_price_usd")),
        "fdv_usd": _f(attrs.get("fdv_usd")),
        "market_cap_usd": _f(attrs.get("market_cap_usd")),
        "reserve_usd": _f(attrs.get("reserve_in_usd"), 0.0) or 0.0,
        "volume_usd": {k: _f(v, 0.0) or 0.0 for k, v in vol.items()},
        "price_change_pct": {k: _f(v) for k, v in chg.items()},
        "tx_h24": {
            "buys": tx.get("buys"), "sells": tx.get("sells"),
            "buyers": tx.get("buyers"), "sellers": tx.get("sellers"),
            "unique_traders": tx.get("unique_traders"),
        },
        "pool_age_hours": age_hours,
        "info": None,  # filled by enrichment
    }


def build_candidates(payloads: list[tuple[str, dict]]) -> list[dict]:
    """payloads: [(source_name, api_response), ...] -> deduped candidates."""
    by_token: dict[str, dict] = {}
    for source, payload in payloads:
        included = {i["id"]: i.get("attributes", {})
                    for i in payload.get("included", [])}
        for pool in payload.get("data", []):
            cand = _pool_to_candidate(pool, included, source)
            if cand is None:
                continue
            if cand["symbol"].upper() in MAJOR_SYMBOLS:
                continue
            prev = by_token.get(cand["token_address"])
            if prev is None:
                by_token[cand["token_address"]] = cand
            else:
                for s in cand["sources"]:
                    if s not in prev["sources"]:
                        prev["sources"].append(s)
                if cand["reserve_usd"] > prev["reserve_usd"]:
                    keep_sources = prev["sources"]
                    cand["sources"] = keep_sources
                    by_token[cand["token_address"]] = cand
    return list(by_token.values())


# ---------------------------------------------------------------------------
# Components. Each returns (score 0-100, evidence dict).
# Percentile-based components need peer value lists, computed in score_all().
# ---------------------------------------------------------------------------

def _turnover(c: dict) -> float | None:
    cap = c.get("market_cap_usd") or c.get("fdv_usd")
    vol = c["volume_usd"].get("h24", 0.0)
    if cap and cap > 0:
        return vol / cap
    return None


def _accel(c: dict) -> float | None:
    vol = c["volume_usd"]
    h24 = vol.get("h24", 0.0)
    if h24 > 0:
        return min((vol.get("h1", 0.0) * 24.0) / h24, 5.0)
    return None


def _traders(c: dict) -> float:
    tx = c["tx_h24"]
    if tx.get("unique_traders") is not None:
        return float(tx["unique_traders"])
    return float((tx.get("buyers") or 0) + (tx.get("sellers") or 0))


def comp_volume_spike(c: dict, peers: dict) -> tuple[float, dict]:
    turnover = _turnover(c)
    accel = _accel(c)
    traders = _traders(c)
    score = (
        0.45 * (_pct_rank(peers["turnover"], turnover) if turnover is not None else 50.0)
        + 0.30 * (_pct_rank(peers["accel"], accel) if accel is not None else 50.0)
        + 0.25 * _pct_rank(peers["traders_log"], math.log1p(traders))
    )
    return score, {
        "volume_h24_usd": c["volume_usd"].get("h24", 0.0),
        "turnover_h24_vs_mcap": round(turnover, 3) if turnover is not None else None,
        "volume_accel_h1_annualised_vs_h24": round(accel, 2) if accel is not None else None,
        "unique_traders_h24": int(traders),
    }


def comp_liquidity(c: dict, peers: dict) -> tuple[float, dict]:
    reserve = c["reserve_usd"]
    cap = c.get("market_cap_usd") or c.get("fdv_usd")
    ratio = min(reserve / cap, 2.0) if cap and cap > 0 else None
    score = (
        0.55 * _pct_rank(peers["reserve_log"], math.log10(max(reserve, 1.0)))
        + 0.45 * (_pct_rank(peers["liq_ratio"], ratio) if ratio is not None else 50.0)
    )
    return score, {
        "reserve_usd": reserve,
        "liquidity_to_mcap": round(ratio, 3) if ratio is not None else None,
    }


def comp_momentum(c: dict) -> tuple[float, dict]:
    chg = c["price_change_pct"]
    windows = {k: chg.get(k) for k in ("m30", "h1", "h6", "h24")}
    known = [v for v in windows.values() if v is not None]
    if not known:
        return 50.0, {"price_change_pct": windows, "note": "no change data"}
    positive_fraction = sum(1 for v in known if v > 0) / len(known)
    h24 = chg.get("h24") or 0.0
    score = 60.0 * positive_fraction + 40.0 * _clamp(h24, 0.0, 100.0) / 100.0
    note = None
    m5 = chg.get("m5")
    if m5 is not None and m5 > 25 and (chg.get("h1") or 0) < 0:
        score = min(score, 30.0)  # single-tick spike already reversing
        note = "flash spike in m5 with negative h1; capped"
    return score, {"price_change_pct": windows, "positive_window_fraction": round(positive_fraction, 2), "note": note}


def comp_holder_structure(c: dict, peers: dict) -> tuple[float, dict]:
    info = c.get("info") or {}
    holders = info.get("holders") or {}
    dist = holders.get("distribution_percentage") or {}
    top10 = _f(dist.get("top_10"))
    count = holders.get("count")
    if top10 is None:
        return 50.0, {"note": "holder distribution unavailable", "holders_count": count}
    concentration = _clamp(110.0 - top10 * 1.8)
    score = 0.70 * concentration
    if count:
        score += 0.30 * _pct_rank(peers["holders_log"], math.log10(max(count, 1)))
    else:
        score += 0.30 * 50.0
    return score, {
        "holders_count": count,
        "top10_holders_pct": top10,
        "top_11_20_pct": _f(dist.get("11_20")),
        "rest_pct": _f(dist.get("rest")),
    }


def comp_safety(c: dict) -> tuple[float, dict]:
    info = c.get("info") or {}
    gt = _f(info.get("gt_score"))
    score = gt if gt is not None else 50.0
    penalties = {}
    # NOTE (live-data quirk, 2026-12-08): the token-info endpoint reports a
    # non-null mint/freeze authority for ~95% of Solana tokens, including
    # established ones, so these flags discriminate weakly. They stay as
    # small penalties; gt_score and developer holding carry the signal.
    if info.get("mint_authority"):
        score -= 10.0
        penalties["mint_authority_active"] = True
    if info.get("freeze_authority"):
        score -= 10.0
        penalties["freeze_authority_active"] = True
    dev_pct = _f(info.get("developer_holding_percentage"), 0.0) or 0.0
    if dev_pct > 0:
        pen = min(dev_pct, 20.0)
        score -= pen
        penalties["developer_holding_pct"] = dev_pct
    return _clamp(score), {"gt_score": gt, "penalties": penalties,
                           "is_honeypot": info.get("is_honeypot")}


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def _liq_ratio(c: dict) -> float | None:
    cap = c.get("market_cap_usd") or c.get("fdv_usd")
    if cap and cap > 0:
        return min(c["reserve_usd"] / cap, 2.0)
    return None


def _peer_lists(cands: list[dict]) -> dict:
    return {
        "turnover": [t for t in (_turnover(c) for c in cands) if t is not None],
        "accel": [a for a in (_accel(c) for c in cands) if a is not None],
        "traders_log": [math.log1p(_traders(c)) for c in cands],
        "reserve_log": [math.log10(max(c["reserve_usd"], 1.0)) for c in cands],
        "liq_ratio": [r for r in (_liq_ratio(c) for c in cands) if r is not None],
        "holders_log": [math.log10(max((c.get("info") or {}).get("holders", {}).get("count") or 1, 1))
                        for c in cands if c.get("info")],
    }


def prelim_score(c: dict, peers: dict) -> tuple[float, dict]:
    parts = {
        "volume_spike": comp_volume_spike(c, peers),
        "liquidity": comp_liquidity(c, peers),
        "momentum_persistence": comp_momentum(c),
    }
    total = sum(PRELIM_WEIGHTS[k] * v[0] for k, v in parts.items())
    return total, {k: {"score": round(v[0], 1), "evidence": v[1]} for k, v in parts.items()}


def hard_filter_reasons(c: dict) -> list[str]:
    reasons = []
    info = c.get("info") or {}
    if info.get("is_honeypot") is True:
        reasons.append("honeypot flag from token info")
    if c["reserve_usd"] < MIN_RESERVE_USD:
        reasons.append(f"reserve ${c['reserve_usd']:.0f} < ${MIN_RESERVE_USD:.0f} minimum")
    if c["volume_usd"].get("h24", 0.0) <= 0:
        reasons.append("zero 24h volume")
    gt = _f(info.get("gt_score"))
    if gt is not None and gt < MIN_GT_SCORE:
        reasons.append(f"gt_score {gt:.1f} < {MIN_GT_SCORE:.0f} minimum")
    return reasons


def final_score(c: dict, peers: dict) -> tuple[float, dict]:
    parts = {
        "volume_spike": comp_volume_spike(c, peers),
        "liquidity": comp_liquidity(c, peers),
        "holder_structure": comp_holder_structure(c, peers),
        "safety": comp_safety(c),
        "momentum_persistence": comp_momentum(c),
    }
    total = sum(WEIGHTS[k] * v[0] for k, v in parts.items())
    return total, {k: {"score": round(v[0], 1), "evidence": v[1]} for k, v in parts.items()}
