"""
標籤回填器 —— 用 GMGN 市值 K 線為快照補上「偵測後 N 內的最高漲幅」。

與收集器解耦，可隨時／排程跑。對每個未標完的快照，抓
[captured_at, captured_at+3天] 的 K 線，把已到期的窗口算出來填入：
    max_return_1h / 6h / 24h / 3d = 窗口內 max(high) / 窗口起點 open
    reaches_2x = max_return_24h >= 2.0

K 線清洗：單根 high > close 10 倍視為壞報價，剔除（原專案踩過的雷：
glitch K 線會製造假 10x 標籤，污染整個資料集）。

死幣處理：快照滿 6 小時仍完全抓不到 K 線 → 各窗口填 0（歸零負樣本）。

用法：
    python scripts/label_returns.py              # 跑一次
    python scripts/label_returns.py --loop       # 每小時一輪
    python scripts/label_returns.py --db my.sqlite
"""
from __future__ import annotations

import argparse
import logging
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import gmgn_client as gmgn

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("label")

HORIZONS = [(3600, "max_return_1h"), (6 * 3600, "max_return_6h"),
            (24 * 3600, "max_return_24h"), (3 * 86400, "max_return_3d")]
MAX_H = 3 * 86400
NODATA_GIVEUP = 6 * 3600


def max_return(candles: list[list], t0: int, horizon: int) -> float | None:
    """[t0, t0+horizon] 內 max(high)/首根 open。剔除 glitch K 線。"""
    sub = [c for c in candles if t0 <= c[0] <= t0 + horizon]
    if not sub:
        return None
    price0 = sub[0][1] or sub[0][4]
    if price0 <= 0:
        return None
    highs = [c[2] for c in sub if c[2] <= c[4] * 10]   # glitch 過濾
    if not highs:
        return None
    return round(max(max(highs) / price0, 1.0), 4)


def label_once(db: sqlite3.Connection) -> tuple[int, int]:
    now = int(time.time())
    rows = db.execute(
        "SELECT id, token_address, captured_at FROM tokens WHERE labeled=0 "
        "ORDER BY captured_at").fetchall()
    updated = completed = 0
    logger.info("待標記 %d 筆", len(rows))
    for sid, addr, t0 in rows:
        age = now - t0
        if age < 3600:
            continue    # 最短窗口都還沒到期
        span = min(age, MAX_H)
        candles = gmgn.mcap_candles(addr, before_ts=t0 + span + 300,
                                    resolution="5m", limit=1000)
        candles = [c for c in candles if t0 <= c[0] <= t0 + span]

        sets, vals = [], []
        if candles:
            for hz, col in HORIZONS:
                if age >= hz:
                    mr = max_return(candles, t0, hz)
                    if mr is not None:
                        sets.append(f"{col}=?")
                        vals.append(mr)
        elif age >= NODATA_GIVEUP:
            # 死幣：正面填 0，讓模型能學失敗樣本
            for _, col in HORIZONS:
                sets.append(f"{col}=?")
                vals.append(0.0)

        done = age >= MAX_H or (not candles and age >= NODATA_GIVEUP)
        if done:
            sets.append("labeled=1")
            mr24 = next((v for s, v in zip(sets, vals) if s.startswith("max_return_24h")), None)
            if mr24 is not None:
                sets.append("reaches_2x=?")
                vals.append(1 if mr24 >= 2.0 else 0)
            completed += 1
        if sets:
            vals.append(sid)
            db.execute(f"UPDATE tokens SET {', '.join(sets)} WHERE id=?", vals)
            db.commit()
            updated += 1
    return updated, completed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="collected.sqlite")
    ap.add_argument("--loop", action="store_true")
    args = ap.parse_args()
    db = sqlite3.connect(args.db)
    while True:
        u, c = label_once(db)
        logger.info("本輪更新 %d、標完成 %d", u, c)
        if not args.loop:
            break
        time.sleep(3600)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n已停止")
