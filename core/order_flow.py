# -*- coding: utf-8 -*-
"""
تحلیل Order Flow - جریان سفارشات
تحلیل عدم تعادل خرید/فروش، حجم کندل‌ها، دلتای تریدهای تیکر
"""

import logging
import numpy as np
from config import ORDER_FLOW_LOOKBACK, DELTA_THRESHOLD, LARGE_VOLUME_MULTIPLIER

logger = logging.getLogger(__name__)


class OrderFlowAnalyzer:
    """تحلیل جریان سفارشات و عدم تعادل بازار"""

    def __init__(self):
        self.lookback = ORDER_FLOW_LOOKBACK
        self.delta_threshold = DELTA_THRESHOLD  # 1.3 (پایین آورده شد)
        self.large_vol_mult = LARGE_VOLUME_MULTIPLIER
    def analyze_candle_flow(self, candles):
        """
        تحلیل جریان سفارشات از روی کندل‌ها
        استفاده از takerBuyVolume که Binance ارائه میده

        برمی‌گردونه:
        {
            "bullish_volume": float,  # حجم خرید
            "bearish_volume": float,  # حجم فروش
            "delta": float,           # تفاوت خرید - فروش
            "delta_ratio": float,     # نسبت خرید/فروش
            "large_candles": list,   # کندل‌های حجم بزرگ
            "trend": str,            # "bullish" / "bearish" / "neutral"
            "score": int,            # 0-100
            "signals": list,         # لیست سیگنال‌های تشخیص داده شده
        }
        """
        if len(candles) < 10:
            return self._empty_result()

        recent = candles[-self.lookback:]
        signals = []

        # محاسبه حجم خرید و فروش
        total_volume = sum(c["volume"] for c in recent)
        total_taker_buy = sum(c.get("takerBuyVolume", 0) for c in recent)

        if total_volume == 0:
            return self._empty_result()

        bullish_volume = total_taker_buy
        bearish_volume = total_volume - total_taker_buy
        delta = bullish_volume - bearish_volume
        delta_ratio = bullish_volume / bearish_volume if bearish_volume > 0 else float("inf")

        # روند حجمی
        if delta_ratio >= self.delta_threshold:
            trend = "bullish"
            signals.append(f"فشار خریدار قوی (نسبت {delta_ratio:.2f}:1)")
        elif delta_ratio <= 1.0 / self.delta_threshold:
            trend = "bearish"
            signals.append(f"فشار فروشنده قوی (نسبت {1/delta_ratio:.2f}:1)")
        else:
            trend = "neutral"
            signals.append(f"تعادل نسبی (نسبت {delta_ratio:.2f}:1)")

        # شناسایی کندل‌های حجم بزرگ (anomaly)
        avg_volume = total_volume / len(recent)
        large_candles = []
        for c in recent:
            if c["volume"] > avg_volume * self.large_vol_mult:
                is_bullish = c["close"] >= c["open"]
                large_candles.append({
                    "time": c["time"],
                    "volume": c["volume"],
                    "bullish": is_bullish,
                    "price": c["close"],
                })
                signals.append(
                    f"کندل حجم بزرگ {'صعودی' if is_bullish else 'نزولی'} در {c['close']:.4f}"
                )

        # تحلیل روند دلتا در 10 کندل اخیر
        recent_10 = recent[-10:]
        deltas = []
        for c in recent_10:
            vol = c["volume"]
            taker_buy = c.get("takerBuyVolume", 0)
            if vol > 0:
                d = (taker_buy - (vol - taker_buy)) / vol
                deltas.append(d)

        delta_trend = "increasing" if len(deltas) >= 4 else "unknown"
        if len(deltas) >= 4:
            half = len(deltas) // 2
            first_half_avg = np.mean(deltas[:half])
            second_half_avg = np.mean(deltas[half:])
            if second_half_avg > first_half_avg:
                delta_trend = "increasing"
                signals.append("دلتای در حال افزایش - روند خرید در حال تقویته")
            else:
                delta_trend = "decreasing"
                signals.append("دلتای در حال کاهش - روند فروش در حال تقویته")

        # محاسبه امتیاز
        score = self._calculate_score(delta_ratio, trend, large_candles, delta_trend)

        return {
            "bullish_volume": bullish_volume,
            "bearish_volume": bearish_volume,
            "delta": delta,
            "delta_ratio": delta_ratio,
            "large_candles": large_candles,
            "trend": trend,
            "delta_trend": delta_trend,
            "score": score,
            "signals": signals,
            "cvd_series": self._calculate_cvd_series(recent),
            "cvd_divergence": self._detect_cvd_divergence(recent),
        }

    def _calculate_cvd_series(self, candles):
        """
        محاسبه Cumulative Volume Delta برای سری کندل‌ها
        CVD = مجموع (takerBuyVolume - takerSellVolume) تجمعی
        
        CVD صعودی + قیمت صعودی = تایید ترند
        CVD نزولی + قیمت صعودی = واگرایی (هشدار برگشت)
        """
        cvd = 0
        cvd_series = []
        for c in candles:
            vol = c["volume"]
            taker_buy = c.get("takerBuyVolume", vol * 0.5)
            taker_sell = vol - taker_buy
            cvd += (taker_buy - taker_sell)
            cvd_series.append(cvd)
        return cvd_series

    def _detect_cvd_divergence(self, candles):
        """
        تشخیص واگرایی CVD با قیمت
        
        Bullish Divergence: قیمت lower low ولی CVD higher low (فروش خسته شده)
        Bearish Divergence: قیمت higher high ولی CVD lower high (خرید خسته شده)
        
        Returns: {"divergence": bool, "type": str, "strength": int}
        """
        if len(candles) < 20:
            return {"divergence": False, "type": "none", "strength": 0}

        # Calculate CVD series
        cvd_series = self._calculate_cvd_series(candles)
        
        # Find swing highs and lows in last 20 candles
        recent_candles = candles[-20:]
        recent_cvd = cvd_series[-20:]
        
        # Find price swings
        price_highs = []
        price_lows = []
        cvd_at_highs = []
        cvd_at_lows = []
        
        for i in range(2, len(recent_candles) - 2):
            # Swing high
            if (recent_candles[i]["high"] > recent_candles[i-1]["high"] and 
                recent_candles[i]["high"] > recent_candles[i-2]["high"] and
                recent_candles[i]["high"] > recent_candles[i+1]["high"] and
                recent_candles[i]["high"] > recent_candles[i+2]["high"]):
                price_highs.append(recent_candles[i]["high"])
                cvd_at_highs.append(recent_cvd[i])
            
            # Swing low
            if (recent_candles[i]["low"] < recent_candles[i-1]["low"] and
                recent_candles[i]["low"] < recent_candles[i-2]["low"] and
                recent_candles[i]["low"] < recent_candles[i+1]["low"] and
                recent_candles[i]["low"] < recent_candles[i+2]["low"]):
                price_lows.append(recent_candles[i]["low"])
                cvd_at_lows.append(recent_cvd[i])
        
        divergence_type = "none"
        strength = 0
        
        # Bearish divergence: higher high in price, lower high in CVD
        if len(price_highs) >= 2 and len(cvd_at_highs) >= 2:
            if price_highs[-1] > price_highs[-2] and cvd_at_highs[-1] < cvd_at_highs[-2]:
                divergence_type = "bearish"
                strength = min(int(abs(cvd_at_highs[-2] - cvd_at_highs[-1]) / max(abs(cvd_at_highs[-2]), 1) * 100), 100)
        
        # Bullish divergence: lower low in price, higher low in CVD
        if len(price_lows) >= 2 and len(cvd_at_lows) >= 2:
            if price_lows[-1] < price_lows[-2] and cvd_at_lows[-1] > cvd_at_lows[-2]:
                if divergence_type == "none":  # Don't override bearish
                    divergence_type = "bullish"
                    strength = min(int(abs(cvd_at_lows[-1] - cvd_at_lows[-2]) / max(abs(cvd_at_lows[-2]), 1) * 100), 100)
        
        return {
            "divergence": divergence_type != "none",
            "type": divergence_type,
            "strength": strength,
            "cvd_current": cvd_series[-1] if cvd_series else 0,
        }

    def calculate_volume_weighted_delta(self, candles):
        """
        محاسبه Volume-Weighted Delta
        delta وزن‌دار با حجم - نشان میده فشار خرید/فروش چقدر قوی بوده
        
        VWD > 0: خریداران حجمی قوی‌تر بودن
        VWD < 0: فروشندگان حجمی قوی‌تر بودن
        """
        if not candles or len(candles) < 5:
            return {"vwd": 0, "direction": "neutral", "strength": 0}
        
        total_vol = sum(c["volume"] for c in candles)
        if total_vol == 0:
            return {"vwd": 0, "direction": "neutral", "strength": 0}
        
        weighted_delta = 0
        for c in candles:
            vol = c["volume"]
            taker_buy = c.get("takerBuyVolume", vol * 0.5)
            taker_sell = vol - taker_buy
            # Weight by volume relative to total
            weight = vol / total_vol
            weighted_delta += (taker_buy - taker_sell) * weight
        
        # Normalize
        vwd_pct = weighted_delta / total_vol if total_vol > 0 else 0
        
        if vwd_pct > 0.15:
            direction = "bullish"
        elif vwd_pct < -0.15:
            direction = "bearish"
        else:
            direction = "neutral"
        
        return {
            "vwd": weighted_delta,
            "vwd_pct": vwd_pct,
            "direction": direction,
            "strength": min(int(abs(vwd_pct) * 200), 100),
        }

    def analyze_trade_flow(self, trades):
        """
        تحلیل جریان تریدهای اخیر (tick-level)
        استفاده از isBuyerMaker برای تشخیص خرید/فروش market

        برمی‌گردونه:
        {
            "buy_volume": float,
            "sell_volume": float,
            "delta": float,
            "ratio": float,
            "large_trades": list,
            "trend": str,
        }
        """
        if not trades or len(trades) < 5:
            return self._empty_trade_result()

        buy_volume = 0
        sell_volume = 0
        large_trades = []

        # محاسبه میانگین حجم برای شناسایی تریدهای بزرگ
        all_volumes = [t["price"] * t["qty"] for t in trades]
        avg_trade = np.mean(all_volumes) if all_volumes else 0
        # کاهش آستانه بزرگ از 5x به 3x میانگین
        large_threshold = avg_trade * 3

        for t in trades:
            notional = t["price"] * t["qty"]
            if t["isBuyerMaker"]:
                sell_volume += notional
                direction = "sell"
            else:
                buy_volume += notional
                direction = "buy"

            if notional > large_threshold:
                large_trades.append({
                    "price": t["price"],
                    "value": notional,
                    "direction": direction,
                })

        total = buy_volume + sell_volume
        if total == 0:
            return self._empty_trade_result()

        delta = buy_volume - sell_volume
        # محاسبه نسبت خرید به کل (0-1) - روان‌تر از نسبت مستقیم
        buy_pct = buy_volume / total

        # آستانه سبک‌تر برای تریدهای اخیر
        if buy_pct >= 0.60:  # 60% خرید = صعودی
            trend = "bullish"
        elif buy_pct <= 0.40:  # 40% خرید = نزولی
            trend = "bearish"
        else:
            trend = "neutral"

        # نسبت برای نمایش (با smoothing)
        ratio = buy_volume / sell_volume if sell_volume > 0 else 999.0

        return {
            "buy_volume": buy_volume,
            "sell_volume": sell_volume,
            "delta": delta,
            "ratio": ratio,
            "buy_pct": buy_pct,
            "large_trades": large_trades,
            "trend": trend,
        }

    def _calculate_score(self, delta_ratio, trend, large_candles, delta_trend):
        """محاسبه امتیاز 0-100 - با وزن بیشتر برای جهت و حجم"""
        score = 50  # پایه

        # امتیاز نسبت دلتا (با وزن بیشتر)
        if trend == "bullish":
            # delta_ratio >= 1.3, هر چه بالاتر امتیاز بیشتر
            score += min(25, int((delta_ratio - 1) * 20))
        elif trend == "bearish":
            score -= min(25, int((1 - 1/delta_ratio) * 20)) if delta_ratio > 0 else 25

        # امتیاز کندل‌های حجم بزرگ (با وزن بیشتر)
        bull_large = sum(1 for c in large_candles if c["bullish"])
        bear_large = sum(1 for c in large_candles if not c["bullish"])
        score += (bull_large - bear_large) * 5

        # امتیاز روند دلتا
        if delta_trend == "increasing":
            score += 12
        elif delta_trend == "decreasing":
            score -= 12

        return max(0, min(100, score))

    def _empty_result(self):
        return {
            "bullish_volume": 0,
            "bearish_volume": 0,
            "delta": 0,
            "delta_ratio": 1.0,
            "large_candles": [],
            "trend": "neutral",
            "delta_trend": "unknown",
            "score": 50,
            "signals": ["داده ناکافی"],
        }

    def _empty_trade_result(self):
        return {
            "buy_volume": 0,
            "sell_volume": 0,
            "delta": 0,
            "ratio": 1.0,
            "large_trades": [],
            "trend": "neutral",
        }
