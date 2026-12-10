#!/usr/bin/env python3
"""Generate the static dashboard page from the latest ranking snapshot.

Reads output/ranking-*.json (latest by name), embeds the data into a single
self-contained index.html. No API key is involved anywhere in this script.
Usage: python3 gen_dashboard.py <output_dir>
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Solana Long-Tail Breakout Radar — Live Dashboard</title>
<meta name="description" content="An AI research agent that scans Solana long-tail tokens hourly, scores breakout signals across five dimensions, and publishes a ranked brief. Data by CoinGecko API.">
<style>
  :root{
    --bg:#0b0e17; --panel:#12172a; --panel2:#171d33; --line:#232b47;
    --text:#e8ecf8; --muted:#9aa5c4; --accent:#9945ff; --accent2:#14f195;
    --warn:#ffb020; --bad:#ff5d73; --good:#14f195;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--text);
    font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;}
  .wrap{max-width:1080px;margin:0 auto;padding:28px 18px 60px}
  header h1{font-size:30px;margin:0 0 6px;letter-spacing:.2px}
  header h1 .grad{background:linear-gradient(90deg,var(--accent),var(--accent2));
    -webkit-background-clip:text;background-clip:text;color:transparent}
  .sub{color:var(--muted);font-size:15px;line-height:1.55;margin:0 0 14px;max-width:760px}
  .attrib{display:inline-block;background:var(--panel2);border:1px solid var(--line);
    border-radius:999px;padding:4px 12px;font-size:12.5px;color:var(--muted)}
  .attrib b{color:var(--text)}
  .chips{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0 8px}
  .chip{background:var(--panel);border:1px solid var(--line);border-radius:10px;
    padding:8px 12px;font-size:13px;color:var(--muted)}
  .chip b{color:var(--text);font-size:15px}
  .snap{color:var(--muted);font-size:12.5px;margin:4px 0 18px}
  table{width:100%;border-collapse:collapse;background:var(--panel);
    border:1px solid var(--line);border-radius:12px;overflow:hidden}
  th,td{padding:10px 10px;text-align:right;font-size:13.5px;white-space:nowrap}
  th{color:var(--muted);font-weight:600;font-size:12px;text-transform:uppercase;
    letter-spacing:.5px;border-bottom:1px solid var(--line);background:var(--panel2)}
  td{border-bottom:1px solid #1a2140}
  tr.main{cursor:pointer}
  tr.main:hover td{background:#161c31}
  .l{text-align:left}
  .rank{color:var(--muted);font-weight:700}
  .sym{font-weight:700;font-size:14.5px}
  .name{color:var(--muted);font-size:11.5px;display:block;max-width:210px;
    overflow:hidden;text-overflow:ellipsis}
  .score{font-weight:800;font-size:15px}
  .bar{height:5px;background:#232b47;border-radius:3px;margin-top:4px;width:86px;margin-left:auto}
  .bar i{display:block;height:100%;border-radius:3px;
    background:linear-gradient(90deg,var(--accent),var(--accent2))}
  .comps{display:flex;gap:5px;justify-content:flex-end}
  .comp{text-align:center}
  .comp .cv{font-size:12px;font-weight:700}
  .comp .cl{font-size:9.5px;color:var(--muted);text-transform:uppercase;letter-spacing:.3px}
  .pos{color:var(--good)} .neg{color:var(--bad)}
  .src{display:inline-block;font-size:10.5px;color:var(--muted);border:1px solid var(--line);
    border-radius:999px;padding:1px 7px;margin-left:5px;vertical-align:2px}
  tr.detail td{white-space:normal;text-align:left;background:#0e1324;font-size:13px;
    line-height:1.6;color:#c6cde6}
  .read{margin:0 0 8px}
  .warnline{color:var(--warn)}
  .ev{display:flex;flex-wrap:wrap;gap:6px 16px;color:var(--muted);font-size:12.5px}
  .ev b{color:var(--text);font-weight:600}
  .addr{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;word-break:break-all}
  a{color:#8ab8ff}
  section.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;
    padding:18px 20px;margin-top:22px}
  section.card h2{margin:0 0 10px;font-size:18px}
  section.card p,section.card li{color:var(--muted);font-size:14px;line-height:1.65}
  section.card ul{margin:6px 0;padding-left:20px}
  footer{margin-top:26px;color:var(--muted);font-size:12.5px;line-height:1.7;text-align:center}
  @media (max-width:760px){ .hideS{display:none} .name{max-width:120px} }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>Solana Long-Tail <span class="grad">Breakout Radar</span></h1>
    <p class="sub">An AI research agent that scans Solana's long tail of new and low-cap tokens
      every hour, enriches the most active candidates, and scores breakout signals across five
      dimensions. It publishes research only — it never trades or moves funds.</p>
    <span class="attrib">Data by <b>CoinGecko API</b></span>
    <div class="chips" id="chips"></div>
    <p class="snap" id="snap"></p>
  </header>

  <table>
    <thead><tr>
      <th class="l">#</th><th class="l">Token</th><th>Score</th>
      <th class="hideS">Price</th><th>24h %</th><th class="hideS">Volume 24h</th>
      <th class="hideS">Liquidity</th><th class="hideS">Pool age</th><th>Five dimensions</th>
    </tr></thead>
    <tbody id="rows"></tbody>
  </table>

  <section class="card">
    <h2>How the score works</h2>
    <p>Every hour the agent merges trending pools, brand-new pools and the highest-volume pools on
      Solana (via the CoinGecko Onchain API), dedupes by token, drops majors and stablecoins, then
      enriches the top candidates with token-level data. Each candidate is scored 0–100:</p>
    <ul>
      <li><b>Volume spike (30%)</b> — 24h turnover vs market cap/FDV, last-hour volume acceleration, unique traders.</li>
      <li><b>Liquidity (20%)</b> — absolute pool reserves and reserve-to-market-cap ratio.</li>
      <li><b>Holder structure (20%)</b> — top-10 holder concentration and holder count. When distribution data is unavailable (common for hours-old tokens) the dimension is scored a disclosed neutral 50 — never fabricated.</li>
      <li><b>Safety (15%)</b> — GeckoTerminal security score, with penalties for active mint/freeze authority and extreme developer holdings.</li>
      <li><b>Momentum persistence (15%)</b> — share of positive price windows (30m / 1h / 6h / 24h); 24h gains are capped at +100% so zero-start pools can't fake momentum.</li>
    </ul>
    <p>Hard filters remove honeypots, pools under $1,000 in reserves, zero-volume pools and
      very low security scores before ranking. Click any row for the evidence behind its score.</p>
  </section>

  <footer>
    Data by CoinGecko API · Snapshot generated by the radar agent from live CoinGecko Onchain data.<br>
    Built for the Solana “Long Tail” hackathon (Superteam × CoinGecko). Research tool only — not financial advice.
  </footer>
</div>
<script>
const DATA = __DATA__;
const $ = s => document.querySelector(s);
function fmtUsd(v){
  if(v==null) return "—";
  if(v>=1e9) return "$"+(v/1e9).toFixed(2)+"B";
  if(v>=1e6) return "$"+(v/1e6).toFixed(2)+"M";
  if(v>=1e3) return "$"+(v/1e3).toFixed(1)+"k";
  return "$"+v.toFixed(2);
}
function fmtPrice(v){
  if(v==null) return "—";
  if(v>=1) return "$"+v.toFixed(3);
  if(v>=0.01) return "$"+v.toFixed(4);
  return "$"+v.toPrecision(3);
}
function fmtPct(v){
  if(v==null) return "—";
  const s=(v>0?"+":"")+v.toFixed(1)+"%";
  return s;
}
function fmtAge(h){
  if(h==null) return "—";
  if(h<24) return h.toFixed(1)+"h";
  return (h/24).toFixed(1)+"d";
}
function esc(s){return String(s==null?"":s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}

const u = DATA.universe || {};
$("#chips").innerHTML =
  `<div class="chip"><b>${u.candidates_after_dedupe ?? "—"}</b> candidates scanned</div>`+
  `<div class="chip"><b>${u.enriched_with_token_info ?? "—"}</b> enriched</div>`+
  `<div class="chip"><b>${u.passed_hard_filters ?? "—"}</b> passed hard filters</div>`+
  `<div class="chip"><b>${DATA.api_calls_this_run ?? "—"}</b> API calls this run</div>`;
const t = new Date(DATA.generated_at_utc);
$("#snap").textContent = "Snapshot: "+t.toUTCString()+" · refreshed hourly by the agent · click a row for evidence";

const COMP_LABEL = {volume_spike:"Vol", liquidity:"Liq", holder_structure:"Hold", safety:"Safe", momentum_persistence:"Mom"};
const rows = $("#rows");
DATA.results.forEach(r=>{
  const m = r.market||{}, c = r.components||{};
  const comps = Object.keys(COMP_LABEL).map(k=>{
    const s = c[k] ? c[k].score : null;
    return `<div class="comp"><div class="cv">${s==null?"—":s.toFixed(0)}</div><div class="cl">${COMP_LABEL[k]}</div></div>`;
  }).join("");
  const srcs = (r.sources||[]).map(s=>`<span class="src">${esc(s.replace("_"," "))}</span>`).join("");
  const tr = document.createElement("tr");
  tr.className="main";
  tr.innerHTML =
    `<td class="l rank">${r.rank}</td>`+
    `<td class="l"><span class="sym">${esc(r.symbol)}</span>${srcs}<span class="name">${esc(r.name)}</span></td>`+
    `<td><span class="score">${r.score.toFixed(1)}</span><div class="bar"><i style="width:${Math.max(0,Math.min(100,r.score))}%"></i></div></td>`+
    `<td class="hideS">${fmtPrice(m.price_usd)}</td>`+
    `<td class="${(m.change_h24_pct||0)>=0?"pos":"neg"}">${fmtPct(m.change_h24_pct)}</td>`+
    `<td class="hideS">${fmtUsd(m.volume_h24_usd)}</td>`+
    `<td class="hideS">${fmtUsd(m.reserve_usd)}</td>`+
    `<td class="hideS">${fmtAge(m.pool_age_hours)}</td>`+
    `<td><div class="comps">${comps}</div></td>`;
  const det = document.createElement("tr");
  det.className="detail"; det.style.display="none";
  det.innerHTML = `<td colspan="9">${detailHtml(r)}</td>`;
  tr.addEventListener("click",()=>{det.style.display = det.style.display==="none" ? "" : "none";});
  rows.appendChild(tr); rows.appendChild(det);
});
function detailHtml(r){
  const c=r.components||{}, ev=[];
  const vs=c.volume_spike?.evidence||{}, lq=c.liquidity?.evidence||{},
        hs=c.holder_structure?.evidence||{}, sf=c.safety?.evidence||{},
        mo=c.momentum_persistence?.evidence||{};
  if(vs.volume_h24_usd!=null) ev.push(`<span>24h volume <b>${fmtUsd(vs.volume_h24_usd)}</b></span>`);
  if(vs.turnover_h24_vs_mcap!=null) ev.push(`<span>turnover <b>${vs.turnover_h24_vs_mcap.toFixed(1)}×</b> mcap/FDV</span>`);
  if(vs.unique_traders_h24!=null) ev.push(`<span>unique traders <b>${vs.unique_traders_h24}</b></span>`);
  if(lq.reserve_usd!=null) ev.push(`<span>reserves <b>${fmtUsd(lq.reserve_usd)}</b></span>`);
  if(hs.holders_count!=null) ev.push(`<span>holders <b>${hs.holders_count}</b></span>`);
  if(hs.note) ev.push(`<span>holders: <b>${esc(hs.note)}</b></span>`);
  if(sf.gt_score!=null) ev.push(`<span>gt_score <b>${sf.gt_score.toFixed(0)}/100</b></span>`);
  if(mo.positive_window_fraction!=null) ev.push(`<span>positive windows <b>${(mo.positive_window_fraction*100).toFixed(0)}%</b></span>`);
  let warns="";
  const pen=sf.penalties||{};
  if(pen.mint_authority_active) warns+=`<div class="warnline">⚠ Mint authority still active</div>`;
  if(pen.freeze_authority_active) warns+=`<div class="warnline">⚠ Freeze authority still active</div>`;
  if(sf.is_honeypot===true) warns+=`<div class="warnline">⚠ Honeypot flagged</div>`;
  const read = esc(r.read||"").replace(/WARNING:/g,"<b>WARNING:</b>");
  return `<p class="read">${read}</p>${warns}`+
    `<div class="ev">${ev.join("")}</div>`+
    `<div class="ev" style="margin-top:6px"><span>Token <span class="addr">${esc(r.token_address)}</span> · `+
    `<a href="https://solscan.io/token/${esc(r.token_address)}" target="_blank" rel="noopener">Solscan</a> · `+
    `<a href="https://www.geckoterminal.com/solana/pools/${esc(r.pool_address)}" target="_blank" rel="noopener">GeckoTerminal pool</a></span></div>`+
    `<div class="ev" style="margin-top:4px"><span>Data by CoinGecko API</span></div>`;
}
</script>
</body>
</html>
"""


def main() -> None:
    out_dir = sys.argv[1]
    snaps = sorted(glob.glob(os.path.join(HERE, "output", "ranking-*.json")))
    if not snaps:
        raise SystemExit("no ranking snapshots found")
    with open(snaps[-1], encoding="utf-8") as f:
        data = json.load(f)
    page = TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False))
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "index.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"wrote {out} from {os.path.basename(snaps[-1])} ({len(page)} bytes)")


if __name__ == "__main__":
    main()
