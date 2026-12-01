# -*- coding: utf-8 -*-
"""
رهگیری واقعی سیگنال‌ها - وین ریت واقعی به جای ادعا

هر سیگنال ارسال‌شده ذخیره می‌شه و بعداً با قیمت واقعی بازار چک می‌شه:
  - آیا TP1 زده شد؟ (WIN)
  - آیا استاپ زده شد؟ (LOSS)
  - یا هنوز بازه؟ (OPEN)

نتیجه در signals_log.json ذخیره می‌شه تا بین ری‌استارت‌ها هم باقی بمونه.
"""

import json
import logging
import os
import time
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

LOG_PATH = os.environ.get("SIGNAL_LOG_PATH", "signals_log.json")

# حداکثر عمر یک سیگنال باز (ساعت) - بعد از این به‌عنوان EXPIRED بسته می‌شه
MAX_OPEN_HOURS = 48


def _now_ms():
    return int(time.time() * 1000)


class SignalTracker:
    def __init__(self, path=LOG_PATH):
        self.path = path
        self.data = self._load()

    # ---------------- storage ----------------
    def _load(self):
        if not os.path.exists(self.path):
            return {"signals": []}
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
            if not isinstance(d, dict) or "signals" not in d:
                return {"signals": []}
            return d
        except Exception as e:
            logger.warning(f"خواندن لاگ سیگنال ناموفق: {e}")
            return {"signals": []}

    def _save(self):
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        except Exception as e:
            logger.warning(f"ذخیره لاگ سیگنال ناموفق: {e}")

    # ---------------- record ----------------
    def record(self, signal: dict):
        """ثبت سیگنال جدید (فقط اگه همون نماد+جهت باز نباشه)"""
        try:
            sym = signal.get("symbol")
            direction = signal.get("direction")
            if not sym or direction not in ("LONG", "SHORT"):
                return
            for s in self.data["signals"]:
                if s["status"] == "OPEN" and s["symbol"] == sym and s["direction"] == direction:
                    return  # تکراری

            self.data["signals"].append({
                "symbol": sym,
                "direction": direction,
                "entry": float(signal.get("entry") or 0),
                "stop": float(signal.get("stop_loss") or 0),
                "tp1": float((signal.get("take_profits") or [0])[0]),
                "score": float(signal.get("score") or 0),
                "opened_at": _now_ms(),
                "opened_iso": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "status": "OPEN",
                "closed_at": None,
                "exit_price": None,
                "pnl_pct": None,
            })
            self._save()
        except Exception as e:
            logger.warning(f"ثبت سیگنال ناموفق: {e}")

    # ---------------- resolve ----------------
    def update(self, market):
        """
        با کندل‌های 1H واقعی چک می‌کنه کدوم سیگنال به TP1 یا استاپ رسیده.
        market: نمونه MarketData
        """
        changed = False
        for s in self.data["signals"]:
            if s["status"] != "OPEN":
                continue
            try:
                candles = market.get_candles_enhanced(s["symbol"], "1h", 200)
                if not candles:
                    continue

                opened = s["opened_at"]
                after = [c for c in candles if (c.get("time") or 0) >= opened]
                if not after:
                    continue

                entry, stop, tp1 = s["entry"], s["stop"], s["tp1"]
                is_long = s["direction"] == "LONG"
                hit = None

                for c in after:
                    hi, lo = c["high"], c["low"]
                    if is_long:
                        if lo <= stop:
                            hit, price = "LOSS", stop
                            break
                        if hi >= tp1:
                            hit, price = "WIN", tp1
                            break
                    else:
                        if hi >= stop:
                            hit, price = "LOSS", stop
                            break
                        if lo <= tp1:
                            hit, price = "WIN", tp1
                            break

                # منقضی شده؟
                age_h = (_now_ms() - opened) / 3600000.0
                if hit is None and age_h >= MAX_OPEN_HOURS:
                    last_price = after[-1]["close"]
                    s["status"] = "EXPIRED"
                    s["exit_price"] = last_price
                    pnl = (last_price - entry) / entry * 100
                    s["pnl_pct"] = pnl if is_long else -pnl
                    s["closed_at"] = _now_ms()
                    changed = True
                    continue

                if hit:
                    s["status"] = hit
                    s["exit_price"] = price
                    pnl = (price - entry) / entry * 100
                    s["pnl_pct"] = pnl if is_long else -pnl
                    s["closed_at"] = _now_ms()
                    changed = True
            except Exception as e:
                logger.debug(f"بررسی سیگنال {s.get('symbol')} ناموفق: {e}")

        if changed:
            self._save()

    # ---------------- stats ----------------
    def stats(self):
        sigs = self.data["signals"]
        closed = [s for s in sigs if s["status"] in ("WIN", "LOSS", "EXPIRED")]
        wins = [s for s in closed if s["status"] == "WIN"]
        losses = [s for s in closed if s["status"] == "LOSS"]
        expired = [s for s in closed if s["status"] == "EXPIRED"]
        open_n = len([s for s in sigs if s["status"] == "OPEN"])

        resolved = len(wins) + len(losses)
        win_rate = (len(wins) / resolved * 100) if resolved else 0.0
        pnls = [s["pnl_pct"] for s in closed if s.get("pnl_pct") is not None]
        avg_pnl = sum(pnls) / len(pnls) if pnls else 0.0
        total_pnl = sum(pnls) if pnls else 0.0

        return {
            "total": len(sigs),
            "open": open_n,
            "wins": len(wins),
            "losses": len(losses),
            "expired": len(expired),
            "win_rate": win_rate,
            "avg_pnl_pct": avg_pnl,
            "total_pnl_pct": total_pnl,
        }

    def report_message(self):
        st = self.stats()
        if st["total"] == 0:
            return "📊 هنوز سیگنالی ثبت نشده - گزارش از اولین سیگنال شروع می‌شه."

        lines = [
            "📊 **گزارش عملکرد واقعی**",
            "",
            f"📌 کل سیگنال‌ها: {st['total']}",
            f"🟢 برنده (TP1): {st['wins']}",
            f"🔴 بازنده (استاپ): {st['losses']}",
            f"⚪ منقضی: {st['expired']}",
            f"⏳ باز: {st['open']}",
            "",
        ]
        if st["wins"] + st["losses"] > 0:
            lines.append(f"🎯 وین ریت واقعی: {st['win_rate']:.1f}%")
            lines.append(f"📈 میانگین سود هر سیگنال: {st['avg_pnl_pct']:+.2f}%")
            lines.append(f"💰 مجموع: {st['total_pnl_pct']:+.2f}%")
        else:
            lines.append("🎯 وین ریت: هنوز سیگنال بسته‌شده نداریم")
        lines.append("")
        lines.append("⚠️ آمار بر اساس TP1 و استاپ واقعی محاسبه می‌شه")
        return "\n".join(lines)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from core.market_data import MarketData

    logging.basicConfig(level=logging.INFO)
    t = SignalTracker()
    t.update(MarketData())
    print(t.report_message())
