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
    sub = [c for c in candles if t0 <= c[0] <= t0 + horizon]
    if not sub:
        return None
    price0 = sub[0][1] or sub[0][4]
    if price0 <= 0:
        return None
    # drop candles whose high looks like a bad print rather than a real trade
    highs = [c[2] for c in sub if c[2] <= c[4] * 10]
    if not highs:
        return None
    return round(max(max(highs) / price0, 1.0), 4)


def label_once(db: sqlite3.Connection) -> tuple[int, int]:
    now = int(time.time())
    rows = db.execute(
        "SELECT id, token_address, captured_at FROM tokens WHERE labeled=0 "
        "ORDER BY captured_at").fetchall()
    updated = completed = 0
    logger.info("%d rows pending label", len(rows))
    for sid, addr, t0 in rows:
        age = now - t0
        if age < 3600:
            continue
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
            # no candles ever showed up: token is dead, label as a 0 return negative sample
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
        logger.info("updated %d, completed %d", u, c)
        if not args.loop:
            break
        time.sleep(3600)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nstopped")
