"""Read-only audit of the live bot's open trades (lakky, 2026-12-05: "are these SL placed perfect").

For each open order in the file given (a list copied from trading-journal's coindcx_live_state.json):
re-fetch Bitunix daily candles, recompute the wick/body stop the bot should have used, the BTC day,
leverage cap and risk, and print the last daily candles. Places nothing.

    python research/live_stop_audit.py ~/open_orders.json

Those are real trades and this repo is public: keep that file and this script's output out of it."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import coindcx_live as live  # noqa: E402
import config  # noqa: E402

DAY = 86400


def day(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%m-%d")


def main(path):
    orders = json.load(open(path))
    now = max(o["sent_ts"] for o in orders) + 3600
    btc = live.daily_candles("BTCUSD", now)
    print("BTC day at", day(orders[0]["sent_ts"]), "=", live.btc_bias(btc, orders[0]["sent_ts"]))
    print("BTC last closes:", [(day(c[0]), c[4]) for c in btc[-4:]])
    for o in sorted(orders, key=lambda o: o["symbol"]):
        d = live.daily_candles(o["symbol"], now)
        t0 = o["sent_ts"]
        sl_bot = live.wick_body_stop(d, t0, o["entry"], o["side"])
        sl_plan = live.wick_body_stop(d, t0, o["plan_entry"], o["side"])
        sl_pct = abs(o["entry"] - o["sl"]) / o["entry"] * 100
        lev_cap = max(1, min(int(config.COINDCX_LIVE_MAX_LEVERAGE), int(live.LIQUIDATION_ROOM / sl_pct)))
        last = [c for c in d if c[0] + DAY <= t0][-3:]
        print(f"\n{o['symbol']} {o['side']} entry {o['entry']} sl {o['sl']} ({sl_pct:.2f}%) lev {o['leverage']} "
              f"(cap {lev_cap}) qty {o['qty']} risk {o['risk']}")
        print(f"  recomputed wick/body SL from fill entry: {sl_bot}  from alert entry {o['plan_entry']}: {sl_plan}  "
              f"match={sl_bot is not None and abs(sl_bot - o['sl']) < 1e-9}")
        for c in last:
            print(f"  {day(c[0])} O {c[1]} H {c[2]} L {c[3]} C {c[4]}")
        later = [c for c in d if c[0] + DAY > t0]
        if later:
            print("  since entry high:", max(c[2] for c in later), "low:", min(c[3] for c in later))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python research/live_stop_audit.py ORDERS.json (kept outside this public repo)")
    main(sys.argv[1])
