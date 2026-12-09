# PROGRESS — Long-Tail Breakout Radar

## 第一阶段（2026-12-08）：数据管线 + 打分 + 实跑 ✅

提交截止 2026-12-16 07:59 CST。本阶段只做管线和打分，不做 UI、
不建 GitHub 仓库、不碰资金/交易。所有展示数据的输出都带
「Data by CoinGecko API」署名。

### 已完成

- `src/coingecko.py` — CoinGecko Pro 客户端。Base
  `https://pro-api.coingecko.com/api/v3`，key 走请求头
  `x-cg-pro-api-key`，**只从环境变量 `COINGECKO_API_KEY` 读**
  （本地运行时从目标 hidden_files 的凭据文件注入），代码和输出里
  从不出现 key。内置 0.15s 最小调用间隔 + 429/5xx 指数退避重试。
- `src/scoring.py` — 按 `docs/scoring-spec.md` 实现：
  - 候选合并：trending pools（2 页）+ new pools（2 页）+ 按 24h
    成交量排序的 pools（1 页），按 base token 去重（同代币保留
    reserve 最高的池），剔除 SOL/USDC 等主流/稳定/包装资产。
  - 初筛分（成交量异动 45% / 流动性 30% / 动量持续性 25%）选
    前 20 名补 token info，再算终分。
  - 五维终分：成交量异动 30%（turnover vs 市值/FDV、近 1 小时
    成交加速、24h 独立交易者数，均按候选集百分位）、流动性 20%
    （绝对 reserve + reserve/市值比）、持有人结构 20%（前 10
    集中度 + 持有人数）、安全 15%（gt_score 为底，mint/freeze
    authority 与开发者持仓罚分）、动量持续性 15%（m30/h1/h6/h24
    正涨窗口占比 + h24 涨幅封顶计分；m5 闪涨但 h1 已转负封顶 30）。
  - 硬过滤（直接剔除并记录理由）：honeypot 标记、reserve < $1,000、
    24h 成交量为 0、gt_score < 15。
  - 每个分量都带 evidence（原始数据），输出可逐条追溯。
- `src/radar.py` — 编排 + 输出：排名 JSON（全量证据 + 被过滤名单 +
  候选池内涨幅榜视图）与英文 markdown 研究简报（前 10 名，每条带
  数据依据的一行解读）。
- `requirements.txt`（requests）、`.env.example` 已修正为 Pro base。

### 实跑结果（真实数据）

定稿运行：2026-12-08 05:59 UTC（`output/ranking-20261208-055959.json`
+ `output/brief-20261208-055959.md`；另有一次同日 05:59 前的试运行
输出在同目录）。

- API 调用：**25 次/轮**（5 个列表调用 + 20 个 token info）。
- 候选池：89 个代币（去重后）→ 补 info 20 个 → 20 个全部通过硬过滤。
- Top 5：ANT 62.4、SANTAHAT 62.0、PsyopAnime 61.3、Poppy 60.3、
  Pistacio 54.9。分数区间 62.4–34.7，区分度正常。
- 证据链完整：20 个入围者中 12 个拿到完整持有人分布，其余在
  evidence 里注明数据缺失并给中性分，没有编造数字。

### API quirks（实测记录）

1. `/onchain/networks/solana/top_gainers_losers` 在 Pro API 返回
   **404**（该端点不存在）→ 涨幅榜改为从候选池按 h24 涨幅派生，
   JSON 里以 `top_gainers_in_universe_h24` 输出。
2. **mint/freeze authority 在约 95% 的代币上都非空**（含 ANT、STONK
   这类老币），区分度很弱 → 罚分由各 −25 降为各 −10；安全维主要靠
   gt_score、开发者持仓（实测抓到 87.7%、93.7% 两例）和前 10
   集中度（实测一例 89.6%）。
3. 池子数据里 `market_cap_usd` 经常为 null → turnover 计算在缺失时
   回退 FDV，简报标注为 "market cap/FDV"。
4. 新生池 h24 涨幅可达 +1,671,561%（QRL），是零起点假象 →
   动量维对 h24 涨幅贡献封顶在 +100%。
5. `is_honeypot` 返回字符串 `"unknown"` 而非布尔值 → 硬过滤只认
   严格的 True，避免误杀。
6. 约 40% 的 token info 没有 holders 分布（多为刚建池数小时的新币）
   → 持有人维给中性 50 分并注明。
7. 限额：Analyst 500 次/分钟、总量 50 万次。本管线一轮 25 次调用，
   客户端自带节流与退避，**余量极大**；后续就算每小时跑一轮也只用
   约 600 次/天。

### 下一步建议（第二阶段）

1. **定时重复运行攒时间序列**：现在的"动量持续性"是单个快照内的
   多窗口一致性；按小时跑并落盘快照后，可以做真正的跨时点持续性
   （异动是否延续到下一小时），这是评委看重的"能可靠地自己跑"。
2. 权重调优（12-09–12-12 计划）：用攒下的快照回看哪些分量对后续
   1–6 小时涨幅真有区分度，再调权重，别拍脑袋。
3. 扩大 enrich 面（20 → 40）或给 new pools 多翻一页，长尾覆盖更全；
   调用量仍远低于限额。
4. 极简网页看板（读最新 JSON 渲染，带署名）+ README 截图、≤3 分钟
   演示视频，按原时间表 12-13–12-14 做。
5. ~~GitHub 仓库归属等 zhang 确认后再建~~ 已完成：2026-12-09 zhang 拍板
   @sea503，仓库 https://github.com/sea503/long-tail-radar 已建并推送
   （src + docs + README + PROGRESS + samples 最新一期简报/排名；推送前
   已用密钥原文全目录 grep 核验，无真实 key 入库）。
