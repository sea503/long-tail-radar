"""Long-Tail Breakout Radar — scan, score, rank, report.

Usage:
    COINGECKO_API_KEY=... python3 -m src.radar [--enrich 20] [--brief-top 10]

Fetches Solana trending pools, new pools and top pools by 24h volume from
the CoinGecko API, enriches the strongest candidates with token info
(holder distribution, gt_score, honeypot / mint / freeze flags), scores
them per docs/scoring-spec.md, and writes:

    output/ranking-<timestamp>.json   full ranked data with evidence
    output/brief-<timestamp>.md       short research brief

Research and monitoring only: no trading, no funds movement.
Data by CoinGecko API.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.coingecko import CoinGeckoClient, CoinGeckoError  # noqa: E402
from src import scoring  # noqa: E402

ATTRIBUTION = "Data by CoinGecko API"


def fmt_usd(x) -> str:
    if x is None:
        return "n/a"
    if x >= 1_000_000:
        return f"${x/1_000_000:.2f}M"
    if x >= 1_000:
        return f"${x/1_000:.1f}k"
    return f"${x:.0f}"


def fmt_pct(x) -> str:
    return "n/a" if x is None else f"{x:+.1f}%"


def fmt_price(x) -> str:
    if x is None:
        return "n/a"
    if x >= 1:
        return f"${x:,.2f}"
    if x >= 0.01:
        return f"${x:.4f}"
    return "$" + f"{x:.10f}".rstrip("0").rstrip(".")


def one_line_read(c: dict, parts: dict) -> str:
    """Plain-language read built only from the candidate's own figures."""
    ev_vol = parts["volume_spike"]["evidence"]
    ev_liq = parts["liquidity"]["evidence"]
    ev_hold = parts["holder_structure"]["evidence"]
    ev_saf = parts["safety"]["evidence"]
    bits = []
    turnover = ev_vol.get("turnover_h24_vs_mcap")
    if turnover is not None:
        t = f"{turnover:.2f}x" if turnover < 10 else f"{turnover:.1f}x"
        bits.append(f"24h volume {fmt_usd(ev_vol['volume_h24_usd'])} is "
                    f"{t} market cap/FDV")
    accel = ev_vol.get("volume_accel_h1_annualised_vs_h24")
    if accel is not None and accel >= 1.3:
        bits.append(f"last-hour volume runs at {accel:.1f}x the daily pace")
    bits.append(f"liquidity {fmt_usd(ev_liq['reserve_usd'])}")
    if ev_hold.get("top10_holders_pct") is not None:
        bits.append(f"top-10 holders own {ev_hold['top10_holders_pct']:.1f}% "
                    f"of supply across {ev_hold.get('holders_count', '?')} holders")
    if ev_saf.get("gt_score") is not None:
        bits.append(f"gt_score {ev_saf['gt_score']:.0f}/100")
    pen = ev_saf.get("penalties") or {}
    if pen.get("mint_authority_active"):
        bits.append("WARNING: mint authority still active")
    if pen.get("freeze_authority_active"):
        bits.append("WARNING: freeze authority still active")
    if pen.get("developer_holding_pct"):
        bits.append(f"developer holds {pen['developer_holding_pct']:.1f}%")
    return "; ".join(bits) + "."


def run(enrich_n: int, brief_top: int, out_dir: str) -> dict:
    client = CoinGeckoClient()

    payloads: list[tuple[str, dict]] = []
    for page in (1, 2):
        payloads.append(("trending", client.trending_pools(page)))
    for page in (1, 2):
        payloads.append(("new_pool", client.new_pools(page)))
    payloads.append(("top_volume", client.top_pools_by_volume(1)))

    candidates = scoring.build_candidates(payloads)
    peers = scoring._peer_lists(candidates)
    for c in candidates:
        c["_prelim"], c["_prelim_parts"] = scoring.prelim_score(c, peers)
    candidates.sort(key=lambda c: c["_prelim"], reverse=True)

    enriched = candidates[:enrich_n]
    for c in enriched:
        try:
            resp = client.token_info(c["token_address"])
            c["info"] = resp.get("data", {}).get("attributes", {})
        except CoinGeckoError as exc:
            c["info"] = {}
            c["info_error"] = str(exc)

    peers = scoring._peer_lists(enriched)
    results, filtered = [], []
    for c in enriched:
        reasons = scoring.hard_filter_reasons(c)
        if reasons:
            filtered.append({"symbol": c["symbol"], "name": c["name"],
                             "token_address": c["token_address"],
                             "reasons": reasons})
            continue
        total, parts = scoring.final_score(c, peers)
        c["_final"], c["_parts"] = total, parts
        results.append(c)
    results.sort(key=lambda c: c["_final"], reverse=True)

    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%d-%H%M%S")
    gainers = sorted(
        (c for c in candidates if (c["price_change_pct"].get("h24") or 0) > 0),
        key=lambda c: c["price_change_pct"]["h24"], reverse=True)[:5]

    out = {
        "generated_at_utc": now.isoformat(),
        "attribution": ATTRIBUTION,
        "network": "solana",
        "api_calls_this_run": client.calls_made,
        "universe": {
            "candidates_after_dedupe": len(candidates),
            "enriched_with_token_info": len(enriched),
            "passed_hard_filters": len(results),
            "filtered_out": len(filtered),
        },
        "top_gainers_in_universe_h24": [
            {"symbol": g["symbol"], "token_address": g["token_address"],
             "change_h24_pct": g["price_change_pct"].get("h24")}
            for g in gainers
        ],
        "results": [],
        "filtered_out": filtered,
    }
    for i, c in enumerate(results, 1):
        out["results"].append({
            "rank": i,
            "symbol": c["symbol"],
            "name": c["name"],
            "token_address": c["token_address"],
            "pool_address": c["pool_address"],
            "sources": c["sources"],
            "score": round(c["_final"], 1),
            "components": c["_parts"],
            "market": {
                "price_usd": c["price_usd"],
                "change_h24_pct": c["price_change_pct"].get("h24"),
                "volume_h24_usd": c["volume_usd"].get("h24"),
                "reserve_usd": c["reserve_usd"],
                "market_cap_usd": c["market_cap_usd"],
                "fdv_usd": c["fdv_usd"],
                "pool_age_hours": (round(c["pool_age_hours"], 1)
                                   if c["pool_age_hours"] is not None else None),
            },
            "read": one_line_read(c, c["_parts"]),
        })

    os.makedirs(out_dir, exist_ok=True)
    json_path = os.path.join(out_dir, f"ranking-{stamp}.json")
    with open(json_path, "w") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)

    brief_path = os.path.join(out_dir, f"brief-{stamp}.md")
    with open(brief_path, "w") as f:
        f.write(render_brief(out, brief_top))

    out["_files"] = {"json": json_path, "brief": brief_path}
    return out


def render_brief(out: dict, top_n: int) -> str:
    u = out["universe"]
    lines = [
        "# Long-Tail Breakout Radar — Solana",
        "",
        f"*{ATTRIBUTION}. Generated {out['generated_at_utc']} (UTC). "
        "Research only — not financial advice, no trading.*",
        "",
        f"Scanned {u['candidates_after_dedupe']} Solana long-tail candidates "
        f"(trending pools, new pools, top pools by 24h volume), enriched the "
        f"top {u['enriched_with_token_info']} with token info, "
        f"{u['filtered_out']} removed by hard safety filters, "
        f"{u['passed_hard_filters']} ranked.",
        "",
        "## Top ranked",
        "",
    ]
    for r in out["results"][:top_n]:
        m = r["market"]
        comp = " · ".join(f"{k.replace('_', ' ')} {v['score']:.0f}"
                          for k, v in r["components"].items())
        lines += [
            f"### {r['rank']}. {r['symbol']} — score {r['score']:.0f}/100",
            "",
            f"- Price {fmt_price(m['price_usd'])} "
            f"({fmt_pct(m['change_h24_pct'])} 24h) · volume {fmt_usd(m['volume_h24_usd'])} · "
            f"liquidity {fmt_usd(m['reserve_usd'])} · mcap {fmt_usd(m['market_cap_usd'])} · "
            f"pool age {m['pool_age_hours']}h · seen in: {', '.join(r['sources'])}",
            f"- Scores: {comp}",
            f"- Read: {r['read']}",
            f"- Token: `{r['token_address']}`",
            "",
        ]
    if out["filtered_out"]:
        lines += ["## Filtered out by hard safety rules", ""]
        for fo in out["filtered_out"]:
            lines.append(f"- **{fo['symbol']}** — {'; '.join(fo['reasons'])}")
        lines.append("")
    lines += [
        "---",
        "Method: volume spike (turnover vs own market cap, hourly volume "
        "acceleration, unique traders), liquidity (absolute + vs market cap), "
        "holder structure (top-10 concentration, holder count), safety "
        "(gt_score, mint/freeze authority, developer holding; honeypot, "
        "sub-$1k liquidity, zero volume and gt_score < 15 are hard excludes), "
        "momentum persistence (share of positive m30/h1/h6/h24 windows).",
        "",
        f"*{ATTRIBUTION}*",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--enrich", type=int, default=20,
                    help="how many top candidates get a token-info call")
    ap.add_argument("--brief-top", type=int, default=10)
    ap.add_argument("--out", default=os.path.join(
        os.path.dirname(__file__), "..", "output"))
    args = ap.parse_args()
    out = run(args.enrich, args.brief_top, os.path.normpath(args.out))
    print(f"API calls: {out['api_calls_this_run']}")
    print(f"Universe: {out['universe']}")
    print(f"Wrote {out['_files']['json']}")
    print(f"Wrote {out['_files']['brief']}")
    for r in out["results"][:5]:
        print(f"  #{r['rank']} {r['symbol']:<12} {r['score']:.1f}")


if __name__ == "__main__":
    main()
