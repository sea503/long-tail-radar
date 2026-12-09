# Scoring spec (draft) — Long-Tail Breakout Radar

Conceptual port of the Undervisited Radar playbook (28/31 checks passed,
outcome "placed" on make.fun) from a fixed practice set to live CoinGecko
Solana data. Every input must come from a CoinGecko response; every
output number cites its source. No invented figures.

## Inputs (CoinGecko, network `solana`)

- New pools / recently listed Solana tokens and gainers lists.
- Token info: price, 24h volume, market cap / FDV, liquidity.
- Price history (short window) for spike detection.
- Holder concentration where the API exposes it; safety signals
  (e.g. honeypot / mint-authority flags where available).

## Scoring dimensions (weights to tune on live data, 12-09–12-12)

1. **Volume spike** — 24h volume vs. the token's own recent baseline and
   vs. peers; the primary breakout signal.
2. **Liquidity** — absolute liquidity and liquidity / market-cap ratio;
   thin books are discounted, not rewarded.
3. **Holder structure** — concentration penalty when a few wallets hold
   most of the supply.
4. **Safety** — hard filters (not scores): fail a token out rather than
   down-rank it when a safety signal fires.
5. **Momentum persistence** — spike sustained across more than one
   observation window scores higher than a single-tick jump.

## Output

Ranked shortlist (top N) with, per token: score breakdown, the raw
CoinGecko figures behind each component, and a one-line plain-language
read. A daily digest form (same shape as the Undervisited report) is the
fallback if the live dashboard slips.

## Guardrails

- Analyst plan budget: 500k calls, 500 RPM — poll on a schedule, cache
  token info, never hammer per-token endpoints in a tight loop.
- API key stays in `.env` only; never in the repo, logs, or chat.
- "Data by CoinGecko API" on every surface that shows the data.
