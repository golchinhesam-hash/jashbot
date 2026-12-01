# -*- coding: utf-8 -*-
"""
تست موتور کندل 1 ساعته
- جهت سیگنال باید با کندل 1H یکی باشه
- ورود/استاپ/تارگت روی سطوح 1H
"""
import sys, time
sys.path.insert(0, ".")

from core.market_data import MarketData
from core.signal_engine import (
    SignalEngine, analyze_1h_momentum, check_1h_direction_consistency,
    analyze_1h_poc, calc_atr,
)

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT"]

def line(c="-"):
    print(c * 78)

md = MarketData()
eng = SignalEngine(md)

for sym in SYMBOLS:
    line("=")
    print(f"SYMBOL: {sym}")
    candles = md.get_candles_enhanced(sym, "1h", 200)
    if not candles or len(candles) < 50:
        print("  ! no data"); continue

    live = candles[-1]
    prev = candles[-2]
    print(f"  live 1H: O={live['open']:.6g} H={live['high']:.6g} L={live['low']:.6g} C={live['close']:.6g} "
          f"({'GREEN' if live['close'] > live['open'] else 'RED'})")
    print(f"  prev 1H: O={prev['open']:.6g} C={prev['close']:.6g} "
          f"({'GREEN' if prev['close'] > prev['open'] else 'RED'})")

    mom = analyze_1h_momentum(candles)
    print(f"  bias={mom['bias']} score={mom['bias_score']:.0f} atr={mom['atr']:.6g} ({mom['atr_pct']:.2f}%) clv={mom['clv']:.2f}")
    for r in mom["reasons"]:
        print(f"    - {r}")

    poc = analyze_1h_poc(candles)
    if poc:
        print(f"  POC={poc['poc']:.6g} VAL={poc['val']:.6g} VAH={poc['vah']:.6g} zone={poc['zone']}")

    for d in ("LONG", "SHORT"):
        chk = check_1h_direction_consistency(candles, d, mom)
        status = "PASS" if chk["ok"] else f"BLOCK({chk['block']})"
        print(f"  {d}: {status}")

    t0 = time.time()
    sig = eng.scan_symbol(sym, sym.replace("USDT", ""), is_shitcoin=False)
    dt = time.time() - t0
    if not sig:
        print("  -> scan returned None"); continue

    print(f"  -> decision={sig['direction']} score={sig.get('score', 0):.0f} ({dt:.1f}s)")
    if sig["direction"] != "NEUTRAL":
        ei = sig.get("entry_info", {})
        print(f"     entry={sig['entry']:.6g}  SL={sig['stop_loss']:.6g}  TPs={[round(t,6) for t in sig['take_profits']]}")
        print(f"     entry_type={ei.get('entry_type')} note={ei.get('note')}")
        print(f"     RR={sig['risk_reward']:.2f}  profit={sig['expected_profit_pct']:.2f}%")
        e, s = sig["entry"], sig["stop_loss"]
        t1 = sig["take_profits"][0]
        direction = sig["direction"]
        ok_dir = ((t1 > e > s) if direction == "LONG" else (t1 < e < s))
        print(f"     ORDER CHECK: {'OK' if ok_dir else 'FAIL'}  (SL/entry/TP1 alignment)")
        lp = candles[-1]["close"]
        if direction == "LONG":
            print(f"     current={lp:.6g} -> entry is {((e-lp)/lp*100):+.2f}% vs market")
        else:
            print(f"     current={lp:.6g} -> entry is {((e-lp)/lp*100):+.2f}% vs market")
    else:
        for r in sig["reasons"][-6:]:
            print(f"     x {r}")

line("=")
print("DONE")
