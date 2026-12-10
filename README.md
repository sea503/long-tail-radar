# Long-Tail Breakout Radar — Solana 长尾代币爆发雷达代理

> DRAFT scaffold, prepared 2026-12-08. Built from 2026-12-08 for the Solana
> "Long Tail" hackathon (Superteam × CoinGecko), AI Agents track.
> Data by CoinGecko API.

An agent that researches, monitors and reports on live CoinGecko data for
long-tail Solana tokens: it scans new pools and low-cap Solana tokens,
scores them on volume spikes, liquidity, holder structure and safety
signals, and publishes a short, source-traceable breakout ranking — no
auto-trading, no movement of funds.

## Status

Phase 1 done (2026-12-08): live data pipeline + scoring + ranked report,
verified end-to-end on real CoinGecko data. The agent now runs hourly,
storing a time series of snapshots. See `PROGRESS.md` for run results
and API quirks. Next: weight tuning, screenshots and the demo video.

## Live demo

**Dashboard: https://sea503.github.io/long-tail-radar/** — the latest
hourly snapshot rendered as a ranked table with per-dimension scores;
click any row for the evidence behind its score. The page in
`dashboard/` is generated from the agent's ranking JSON by
`gen_dashboard.py` (snapshot data baked in; no API key involved).
Data by CoinGecko API.

## Install

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # fill in COINGECKO_API_KEY (never commit .env)
python3 -m src.radar              # writes output/ranking-<ts>.json + output/brief-<ts>.md
```

## How CoinGecko API is used

Pro API (`https://pro-api.coingecko.com/api/v3`, key sent as the
`x-cg-pro-api-key` header, read from the `COINGECKO_API_KEY` environment
variable only). Endpoints, all on network `solana`:

- `GET /onchain/networks/solana/trending_pools` (pages 1–2)
- `GET /onchain/networks/solana/new_pools` (pages 1–2)
- `GET /onchain/networks/solana/pools?sort=h24_volume_usd_desc` (page 1)
- `GET /onchain/networks/solana/tokens/{address}/info` — for the top 20
  candidates only: holder count and distribution, gt_score, honeypot /
  mint / freeze authority flags, developer holding.

One full run costs **25 API calls** (Analyst plan: 500k calls, 500 RPM,
free until 2026-12-31), with client-side throttling and backoff. The
gainers view is derived from the candidate pool's h24 price change —
the dedicated onchain gainers endpoint returns 404 on the Pro API.
Every number the radar outputs traces to a CoinGecko response; each
score component stores the raw figures it used as evidence.

## How Solana is used

The radar consumes CoinGecko's on-chain Solana data (network id:
`solana`): new pools, token info and holder data for Solana tokens.
No wallet connection, no signing, no transactions — research and
monitoring only, as the track FAQ allows.

## Attribution

All places that display CoinGecko data are marked "Data by CoinGecko API"
per the hackathon attribution guide.

## Submission checklist (official "What to submit")

- [ ] Live demo / repo link
- [ ] Public GitHub repo (README + `.env.example`, no real key in repo)
- [ ] Demo video ≤ 3 min (YouTube / Loom / X, public link)
- [ ] 2–4 screenshots or GIFs
- [ ] "How CoinGecko API is used" + "How Solana is used" sections (above)
- [ ] Note what was newly built from 2026-12-08 (this is a fresh project)
