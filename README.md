# Solana Memecoin Dataset

Solana 迷因幣（memecoin）早期快照資料集 + GMGN 爬蟲腳本。

2026 年 6 月（06-10 ～ 06-30，約 20 天）持續監控 pump.fun 剛畢業新幣與 GMGN 熱榜，
對每個候選幣拍下**偵測當下的特徵快照**（籌碼結構、聰明錢、合約安全、交易行為、
動能軌跡），並在事後回填**偵測後 1h/6h/24h/3d 的真實最高漲幅**作為標籤。
原本用於訓練「早期買入」ML 模型，專案已收攤，資料與收集腳本開源供研究使用。

> **This is a labeled snapshot dataset of ~44k early-stage Solana memecoin
> observations (June 2026), with 9.5M wallet-level trades, OHLCV candles, and
> wallet profiles. Each snapshot carries ~80 features captured at detection
> time and forward-looking max-return labels (1h/6h/24h/3d). Collection
> scripts (GMGN.ai only) are included.**

## 資料集總覽

| 檔案 | 列數 | 內容 |
|---|---|---|
| `data/tokens.parquet` | 44,460 | 主資料集：每幣每次偵測一列快照 + 事後漲幅標籤 |
| `data/trades-000..003.parquet` | 9,500,565 | 錢包層級交易紀錄（wallet × token 買/賣，建圖用） |
| `data/ohlcv.parquet` | 272,426 | 15 分鐘 K 線（標籤窗口內，USD 計價） |
| `data/sequences.parquet` | 506,628 | 發幣→偵測的定長時間桶序列（20 桶 × 5 特徵，LSTM 用） |
| `data/wallets.parquet` | 11,817 | 錢包檔案：GMGN 標籤、勝率、盈虧比、PageRank |
| `data/wallet_funding.parquet` | 15,493 | 錢包資金來源邊（誰打錢給誰，找集團用） |

所有地址皆為公開鏈上資料。快速上手：

```python
import pandas as pd

tokens = pd.read_parquet("data/tokens.parquet")
trades = pd.concat(pd.read_parquet(f"data/trades-{i:03d}.parquet") for i in range(4))

# 例：偵測後 24h 內翻倍（2x）的比例
print(tokens["reaches_2x"].mean())          # ≈ 0.11
# 例：某幣的完整買賣流
trades[trades.token_address == tokens.token_address.iloc[0]]
```

## `tokens.parquet` 欄位說明

一列 = 一次偵測快照。`sample_id` 為主鍵，`sequences.parquet` 以它關聯。

**識別與時點**
| 欄位 | 說明 |
|---|---|
| `sample_id` | 快照主鍵 |
| `token_address` / `symbol` / `pool_address` | 代幣 mint 地址 / 代號 / 主池地址 |
| `captured_at` | 快照時間（UTC） |
| `time_since_launch_sec` | 發幣至快照的秒數 |
| `price_at_capture`, `market_cap_usd`, `liquidity_usd`, `volume_h24`, `number_markets` | 快照當下行情 |

**籌碼結構（GMGN）**
| 欄位 | 說明 |
|---|---|
| `holder_count`, `top10_holder_pct` | 持倉人數、前 10 地址持倉比例 |
| `dev_remaining_pct`, `rat_position_pct` | dev 剩餘持倉、老鼠倉比例 |
| `sniper_count`, `new_wallet_count`, `smart_money_count`, `smart_money_pct` | 狙擊/新錢包/聰明錢數量 |
| `cluster_count`, `cluster_max_pct`, `cluster_top3_pct`, `cluster_newest_days` | 持倉錢包「建立時間集群」分析（找一人多包） |
| `bundler_pct_holders`, `fresh_wallet_pct`, `insider_pct_holders`, `sniper_pct_holders`, `kol_pct_holders`, `smart_pct_holders` | 各類標籤錢包佔持倉人比例 |
| `only_buy_pct`, `low_freq_pct`, `fishing_pct`, `profitable_pct`, `pool_pct` | 行為型持倉比例（只買不賣/低頻/釣魚/獲利中/池子） |

**合約安全與社群**
| 欄位 | 說明 |
|---|---|
| `mint_disabled`, `freeze_disabled` | mint / freeze 權限已放棄 |
| `lp_burned_pct`, `rug_probability` | LP 燒毀比例、貔貅/rug 風險 |
| `has_twitter`, `has_website`, `has_telegram` | 社群連結存在 |
| `is_boosted`, `boost_amount`, `boost_total` | DexScreener 付費 boost |
| `tg_mention_count` | Telegram 頻道提及數（覆蓋稀疏，約 5%） |

**交易行為（快照前最近 200 筆交易現算）**
| 欄位 | 說明 |
|---|---|
| `price_change_1h`, `price_change_6h` | 快照時點動能 |
| `unique_buyers`, `unique_sellers`, `active_wallets` | 獨立買家/賣家/活躍錢包 |
| `buy_usd_1h`, `sell_usd_1h`, `net_flow_usd`, `trade_buy_sell_ratio` | 資金流 |
| `smart_buy_1h`, `kol_buy_1h`, `smart_concurrent_15m` | 聰明錢/KOL 買入、15 分鐘內共買數 |
| `flipper_ratio`, `large_buy_streak`, `seller_loss_ratio` | 快進快出比例、連續大買、賣家虧損佔比 |
| `bundler_ratio`, `top_holder_ratio` | 綑綁/大戶錢包佔活躍比例（控盤信號） |
| `insider_cluster_size`, `insider_holding_ratio`, `insider_net_usd` | 內幕集群規模/持倉/淨流 |
| `known_smart_count`, `known_insider_count` | 命中自建地址庫的聰明錢/內幕數 |
| `smart_ratio`, `early_smart_ratio`, `smart_earliness` | 聰明錢佔比與進場早晚 |
| `crew_cohesion` | 買家集群共現度（高 = 綑莊洗量班底，**反向**信號） |

**動能軌跡（發幣→偵測的成交序列，切早/中/晚三段）**
`buy_early`, `buy_late`, `buy_total`, `buy_last10`, `sell_late`,
`n_early`, `n_late`, `buyers_early`, `buyers_late`, `smart_entry_rec`
（聰明錢進場時點越晚越近期 = `smart_entry_rec` 越高；這組特徵是原專案
增量最大的一組，ΔAUC +0.0095）

**標籤（事後回填，勿當特徵——會 leak）**
| 欄位 | 說明 |
|---|---|
| `max_return_1h/6h/24h/3d` | 偵測後 N 內最高價 / 偵測價（1.0 = 沒漲；0.0 = 死幣歸零） |
| `reaches_2x` | 24h 內是否翻倍 |
| `runner_peak_x` | 最高倍數（跑更遠的幣） |
| `staged_exit_return` | 階梯出場模擬（50% at 2x…）的實際回收倍數 |
| `scalp_exit_return`, `close_return_1h`, `mdd_from_peak`, `time_to_peak_sec` | 短打出場模擬與路徑統計 |

## 其他檔案

**`trades-*.parquet`** — `wallet, token_address, side(buy/sell), amount_usd, ts`。
同一錢包同幣多筆屬正常（分批買賣）。可建 Wallet↔Token 二部圖。
⚠️ 950 萬列，整批載入約需 2GB+ RAM，建議用 `pyarrow.dataset` 或 DuckDB 過濾後再讀。

**`ohlcv.parquet`** — `token_address, ts, open, high, low, close, volume`（15m，USD）。
只涵蓋各快照的標籤窗口（偵測後 ≤3 天），非全歷史。
⚠️ 已知有少數 glitch K 線（單根 high 異常），計算漲幅時建議剔除 `high > close*10` 的根。

**`sequences.parquet`** — `sample_id, bucket(0-19), buy_usd, sell_usd, n_trades, n_smart_buy, n_buyers`。
發幣→偵測時間等分 20 桶，桶內聚合。與 `tokens.parquet` 以 `sample_id` 關聯。

**`wallets.parquet`** — `address, wallet_type(smart_money/insider/normal), labels(GMGN 標籤，|分隔), win_rate, avg_pnl_ratio, trade_count_90d, avg_holding_hours, pagerank, cluster_id, …`
`smart_money` 定義：歷史命中率 ≥40%（n≥5）**且真實現金 PnL ≥ 1.0**（賣出 USD ≥ 買入 USD）。

**`wallet_funding.parquet`** — `wallet, funder, ts, amount_sol`。錢包的 SOL 資金來源
（此表來源為 Helius RPC 歷史交易，其餘資料皆來自 GMGN）。

## 已知偏差與注意事項（重要）

1. **倖存者偏差**：收集管線偏向「活到被偵測」的幣，樣本 2x 率 ~11% 略高於全體真實值。
2. **標籤已清洗**：glitch K 線（單根 high/low > 50x）造成的假陽性已剔除重標。
3. **時間範圍僅 20 天**（2026-06），單一市場情勢，外推請謹慎。
4. **`tg_mention_count` 稀疏**（覆蓋 ~5%）；DexScreener boost 欄位僅 06-10 後有值。
5. 原專案結論供參：鏈上特徵預測 AUC 天花板約 0.745；肥尾（10x+）由鏈下敘事驅動，
   鏈上特徵預測不了。細節見原始研究記錄。

## 爬蟲腳本（`scripts/`，來源統一為 GMGN.ai）

自成一體、開箱即用（SQLite 輸出），不需要資料庫伺服器：

```bash
pip install -r requirements.txt

python scripts/collect.py --loop         # 發掘 + 快照收集（每 10 分鐘一輪）
python scripts/label_returns.py --loop   # 標籤回填（每小時一輪）
```

| 檔案 | 功能 |
|---|---|
| `gmgn_client.py` | GMGN 統一客戶端：發掘（剛畢業/熱榜）、token 特徵、交易紀錄、市值 K 線 |
| `collect.py` | 主收集器：發掘候選 → 特徵快照 + 交易 → `collected.sqlite` |
| `label_returns.py` | 事後標籤：GMGN K 線 → `max_return_*` / `reaches_2x` 回填 |

**連線方式**：預設用 `curl_cffi` 模擬 Chrome TLS 指紋直連 GMGN web API——
住宅 IP 通常暢通；**資料中心 IP（AWS/GCP/VPS）會被 Cloudflare 擋**。
被擋時可安裝 GMGN 官方 CLI 並設 `GMGN_API_KEY` 環境變數，腳本會自動改走
官方 API（任何 IP 可用；發掘功能亦需要 CLI）。

**限速**：腳本內建每請求 1–2 秒間隔與 429 退避。請勿調快，尊重服務方。

注意：開源版腳本是原收集管線的精簡重寫（原版寫 PostgreSQL、來源混雜
GMGN/DexScreener/GeckoTerminal/Birdeye/Helius）。資料集中的欄位比腳本
產出的多，但核心特徵與標籤邏輯一致。

## 授權

資料集與程式碼以 MIT 授權釋出。資料僅供研究；**不構成投資建議**。
迷因幣交易極高風險，本資料集的原專案最終因期望值不足而放棄實盤。
