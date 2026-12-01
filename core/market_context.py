# -*- coding: utf-8 -*-
"""
Market Context Analyzer
تحلیل زمینه بازار برای فیلتر کردن سیگنال‌های ضعیف
شامل:
1. BTC Trend Direction (تأثیر BTC روی altcoin)
2. Market Regime Detection (ADX-based: Trending vs Ranging)
3. BTC-Altcoin Correlation
4. Market Structure (BOS/CHoCH)
"""

import logging
import numpy as np

logger = logging.getLogger(__name__)


class MarketContextAnalyzer:
    """
    تحلیل زمینه کلی بازار
    برای جلوگیری از سیگنال‌هایی که برخلاف جهت اصلی بازار هستن
    
    شامل:
    1. BTC Trend Direction (تأثیر BTC روی altcoin)
    2. Market Regime Detection (ADX-based: Trending vs Ranging)
    3. BTC-Altcoin Correlation
    4. Market Structure (BOS/CHoCH)
    5. RSI (overbought/oversold)
    6. Volume Profile (high volume nodes = S/R)
    7. Volatility Regime (ATR-based)
    """

    def __init__(self):
        # ADX settings
        self.adx_period = 14
        self.adx_threshold_trending = 25
        self.adx_threshold_ranging = 20
        # Correlation settings
        self.corr_lookback = 20
        # Structure settings
        self.structure_lookback = 50
        # RSI settings
        self.rsi_period = 14
        self.rsi_overbought = 70
        self.rsi_oversold = 30
        # Volume profile settings
        self.vp_bins = 20

    def calculate_adx(self, candles):
        """
        محاسبه ADX (Average Directional Index)
        برای تشخیص رونددار بودن یا رنج بودن بازار
        
        ADX > 25: روند قوی
        ADX 20-25: روند متوسط
        ADX < 20: رنج
        """
        if len(candles) < self.adx_period * 2 + 1:
            return {"adx": 50, "di_plus": 50, "di_minus": 50, "regime": "unknown"}

        highs = [c["high"] for c in candles]
        lows = [c["low"] for c in candles]
        closes = [c["close"] for c in candles]

        # Calculate +DM and -DM
        plus_dm = []
        minus_dm = []
        tr_list = []

        for i in range(1, len(candles)):
            up_move = highs[i] - highs[i - 1]
            down_move = lows[i - 1] - lows[i]

            if up_move > down_move and up_move > 0:
                plus_dm.append(up_move)
            else:
                plus_dm.append(0)

            if down_move > up_move and down_move > 0:
                minus_dm.append(down_move)
            else:
                minus_dm.append(0)

            # True Range
            tr = max(
                highs[i] - lows[i],
                abs(highs[i] - closes[i - 1]),
                abs(lows[i] - closes[i - 1])
            )
            tr_list.append(tr)

        # Smooth with Wilder's method
        def wilder_smooth(values, period):
            smoothed = [np.mean(values[:period])]
            for i in range(period, len(values)):
                smoothed.append(smoothed[-1] - smoothed[-1] / period + values[i])
            return smoothed

        atr = wilder_smooth(tr_list, self.adx_period)
        smoothed_plus_dm = wilder_smooth(plus_dm, self.adx_period)
        smoothed_minus_dm = wilder_smooth(minus_dm, self.adx_period)

        if len(atr) < 2 or atr[-1] == 0:
            return {"adx": 50, "di_plus": 50, "di_minus": 50, "regime": "unknown"}

        # +DI and -DI
        di_plus = 100 * smoothed_plus_dm[-1] / atr[-1] if len(smoothed_plus_dm) > 0 else 0
        di_minus = 100 * smoothed_minus_dm[-1] / atr[-1] if len(smoothed_minus_dm) > 0 else 0

        # DX
        dx = 100 * abs(di_plus - di_minus) / (di_plus + di_minus) if (di_plus + di_minus) > 0 else 0

        # ADX (smooth DX)
        dx_values = []
        for i in range(len(smoothed_plus_dm)):
            if i < len(atr) and atr[i] > 0:
                pp = smoothed_plus_dm[i]
                mm = smoothed_minus_dm[i] if i < len(smoothed_minus_dm) else 0
                if pp + mm > 0:
                    dx_values.append(100 * abs(pp - mm) / (pp + mm))

        adx = np.mean(dx_values[-self.adx_period:]) if dx_values else dx

        # Determine regime
        if adx > self.adx_threshold_trending:
            if di_plus > di_minus:
                regime = "strong_trend_up"
            else:
                regime = "strong_trend_down"
        elif adx > self.adx_threshold_ranging:
            if di_plus > di_minus:
                regime = "trend_up"
            else:
                regime = "trend_down"
        else:
            regime = "ranging"

        return {
            "adx": round(adx, 2),
            "di_plus": round(di_plus, 2),
            "di_minus": round(di_minus, 2),
            "regime": regime,
        }

    def analyze_btc_trend(self, btc_candles):
        """
        تحلیل ترند BTC
        Returns: trend direction, strength, recent momentum
        """
        if not btc_candles or len(btc_candles) < 20:
            return {"trend": "unknown", "strength": 0, "momentum": 0, "score": 50}

        closes = [c["close"] for c in btc_candles]
        current = closes[-1]

        # EMA 20
        ema20 = self._calculate_ema(closes, 20)
        # EMA 50
        ema50 = self._calculate_ema(closes, 50)

        if len(ema20) < 2 or len(ema50) < 1:
            return {"trend": "unknown", "strength": 0, "momentum": 0, "score": 50}

        # Trend direction
        if current > ema20[-1] > ema50[-1]:
            trend = "bullish"
            score = 70
        elif current < ema20[-1] < ema50[-1]:
            trend = "bearish"
            score = 30
        elif current > ema20[-1]:
            trend = "weak_bullish"
            score = 55
        elif current < ema20[-1]:
            trend = "weak_bearish"
            score = 45
        else:
            trend = "neutral"
            score = 50

        # Momentum (last 5 candles change %)
        if len(closes) >= 6:
            momentum = (closes[-1] - closes[-6]) / closes[-6] * 100
        else:
            momentum = 0

        # Strength (how far from EMA20)
        dist_from_ema20 = abs(current - ema20[-1]) / current * 100

        return {
            "trend": trend,
            "strength": round(dist_from_ema20, 2),
            "momentum": round(momentum, 2),
            "score": score,
            "ema20": ema20[-1],
            "ema50": ema50[-1],
        }

    def calculate_correlation(self, symbol_candles, btc_candles):
        """
        محاسبه همبستگی بین ارز و BTC
        Returns: correlation coefficient (-1 to 1)
        """
        if not symbol_candles or not btc_candles:
            return {"correlation": 0, "alignment": "unknown"}

        # Get closing prices
        symbol_closes = [c["close"] for c in symbol_candles[-self.corr_lookback:]]
        btc_closes = [c["close"] for c in btc_candles[-self.corr_lookback:]]

        if len(symbol_closes) < 10 or len(btc_closes) < 10:
            return {"correlation": 0, "alignment": "unknown"}

        # Calculate returns
        symbol_returns = []
        btc_returns = []

        for i in range(1, len(symbol_closes)):
            symbol_returns.append((symbol_closes[i] - symbol_closes[i - 1]) / symbol_closes[i - 1])
            btc_returns.append((btc_closes[i] - btc_closes[i - 1]) / btc_closes[i - 1])

        if len(symbol_returns) < 5:
            return {"correlation": 0, "alignment": "unknown"}

        # Pearson correlation
        corr = np.corrcoef(symbol_returns, btc_returns)[0, 1]
        if np.isnan(corr):
            corr = 0

        if corr > 0.7:
            alignment = "strong_positive"
        elif corr > 0.3:
            alignment = "positive"
        elif corr < -0.7:
            alignment = "strong_negative"
        elif corr < -0.3:
            alignment = "negative"
        else:
            alignment = "neutral"

        return {
            "correlation": round(corr, 3),
            "alignment": alignment,
        }

    def detect_market_structure(self, candles):
        """
        تشخیص ساختار بازار (BOS/CHoCH)
        
        Break of Structure (BOS): شکست high/low قبلی در جهت ترند
        Change of Character (CHoCH): اولین شکست خلاف جهت ترند = تغییر احتمالی
        """
        if len(candles) < self.structure_lookback:
            return {"structure": "unknown", "bos": False, "choch": False}

        highs = [c["high"] for c in candles[-self.structure_lookback:]]
        lows = [c["low"] for c in candles[-self.structure_lookback:]]
        closes = [c["close"] for c in candles[-self.structure_lookback:]]

        # Find swing highs and lows (simplified)
        swing_highs = []
        swing_lows = []

        for i in range(2, len(highs) - 2):
            if highs[i] > highs[i - 1] and highs[i] > highs[i - 2] and highs[i] > highs[i + 1] and highs[i] > highs[i + 2]:
                swing_highs.append((i, highs[i]))
            if lows[i] < lows[i - 1] and lows[i] < lows[i - 2] and lows[i] < lows[i + 1] and lows[i] < lows[i + 2]:
                swing_lows.append((i, lows[i]))

        if len(swing_highs) < 2 or len(swing_lows) < 2:
            return {"structure": "unknown", "bos": False, "choch": False}

        # Check for BOS (higher high in uptrend / lower low in downtrend)
        last_two_highs = swing_highs[-2:]
        last_two_lows = swing_lows[-2:]

        bos_bullish = last_two_highs[-1][1] > last_two_highs[0][1]
        bos_bearish = last_two_lows[-1][1] < last_two_lows[0][1]

        # Check for CHoCH (first break against trend)
        # In uptrend: lower low = CHoCH
        # In downtrend: higher high = CHoCH
        recent_trend = "up" if closes[-1] > np.mean(closes[-20:]) else "down"

        choch_bearish = recent_trend == "up" and last_two_lows[-1][1] < last_two_lows[0][1]
        choch_bullish = recent_trend == "down" and last_two_highs[-1][1] > last_two_highs[0][1]

        if bos_bullish:
            structure = "bullish_bos"
        elif bos_bearish:
            structure = "bearish_bos"
        elif choch_bullish:
            structure = "bullish_choch"
        elif choch_bearish:
            structure = "bearish_choch"
        else:
            structure = "consolidating"

        return {
            "structure": structure,
            "bos": bos_bullish or bos_bearish,
            "choch": choch_bullish or choch_bearish,
            "recent_trend": recent_trend,
            "swing_highs": len(swing_highs),
            "swing_lows": len(swing_lows),
        }

    def calculate_rsi(self, candles, period=14):
        """
        محاسبه RSI (Relative Strength Index)
        RSI > 70: اشباع خرید (overbought) - احتمال برگشت نزولی
        RSI < 30: اشباع فروش (oversold) - احتمال برگشت صعودی
        RSI 40-60: خنثی
        """
        if len(candles) < period + 1:
            return {"rsi": 50, "signal": "neutral"}
        
        closes = [c["close"] for c in candles]
        gains = []
        losses = []
        
        for i in range(1, len(closes)):
            change = closes[i] - closes[i-1]
            if change > 0:
                gains.append(change)
                losses.append(0)
            else:
                gains.append(0)
                losses.append(abs(change))
        
        # Wilder's smoothing
        avg_gain = np.mean(gains[:period])
        avg_loss = np.mean(losses[:period])
        
        for i in range(period, len(gains)):
            avg_gain = (avg_gain * (period - 1) + gains[i]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        
        if avg_loss == 0:
            rsi = 100.0
        else:
            rs = avg_gain / avg_loss
            rsi = 100 - (100 / (1 + rs))
        
        # RSI trend (rising or falling)
        if len(closes) >= period * 2 + 1:
            prev_gains = []
            prev_losses = []
            prev_closes = closes[:period+1]
            for i in range(1, len(prev_closes)):
                change = prev_closes[i] - prev_closes[i-1]
                if change > 0:
                    prev_gains.append(change)
                    prev_losses.append(0)
                else:
                    prev_gains.append(0)
                    prev_losses.append(abs(change))
            prev_avg_gain = np.mean(prev_gains)
            prev_avg_loss = np.mean(prev_losses)
            if prev_avg_loss > 0:
                prev_rs = prev_avg_gain / prev_avg_loss
                prev_rsi = 100 - (100 / (1 + prev_rs))
            else:
                prev_rsi = 100
            rsi_trend = "rising" if rsi > prev_rsi else "falling"
        else:
            rsi_trend = "unknown"
        
        signal = "neutral"
        if rsi > self.rsi_overbought:
            signal = "overbought"
        elif rsi < self.rsi_oversold:
            signal = "oversold"
        elif rsi > 55:
            signal = "bullish"
        elif rsi < 45:
            signal = "bearish"
        
        return {
            "rsi": round(rsi, 2),
            "signal": signal,
            "trend": rsi_trend,
        }

    def calculate_volume_profile(self, candles, bins=20):
        """
        محاسبه Volume Profile
        پیدا کردن سطوحی که بیشترین حجم معاملات صورت گرفته
        
        High Volume Nodes (HVN) = سطوح حمایت/مقاومت قوی
        Low Volume Nodes (LVN) = سطوحی که قیمت سریع رد میشه
        
        Returns: {nodes: [...], hvn: price, lvn: price, current_poc: price}
        """
        if len(candles) < 10:
            return {"nodes": [], "hvn": None, "lvn": None, "poc": None}
        
        # Get price range
        all_highs = [c["high"] for c in candles]
        all_lows = [c["low"] for c in candles]
        price_max = max(all_highs)
        price_min = min(all_lows)
        
        if price_max == price_min:
            return {"nodes": [], "hvn": None, "lvn": None, "poc": None}
        
        # Create bins
        bin_size = (price_max - price_min) / bins
        bin_volumes = [0] * bins
        bin_prices = [price_min + (i + 0.5) * bin_size for i in range(bins)]
        
        # Distribute volume into bins
        for c in candles:
            vol = c["volume"]
            # Distribute volume across the candle's range
            c_low = c["low"]
            c_high = c["high"]
            
            start_bin = int((c_low - price_min) / bin_size)
            end_bin = int((c_high - price_min) / bin_size)
            start_bin = max(0, min(bins - 1, start_bin))
            end_bin = max(0, min(bins - 1, end_bin))
            
            if start_bin == end_bin:
                bin_volumes[start_bin] += vol
            else:
                # Distribute proportionally
                per_bin = vol / (end_bin - start_bin + 1)
                for b in range(start_bin, end_bin + 1):
                    bin_volumes[b] += per_bin
        
        # Find Point of Control (POC) - highest volume bin
        poc_idx = bin_volumes.index(max(bin_volumes))
        poc_price = bin_prices[poc_idx]
        
        # Find HVN and LVN
        avg_vol = np.mean(bin_volumes)
        hvn_nodes = [(bin_prices[i], bin_volumes[i]) for i in range(bins) if bin_volumes[i] > avg_vol * 1.5]
        lvn_nodes = [(bin_prices[i], bin_volumes[i]) for i in range(bins) if bin_volumes[i] < avg_vol * 0.5]
        
        current_price = candles[-1]["close"]
        
        # Find nearest HVN above and below
        hvn_above = None
        hvn_below = None
        for price, vol in hvn_nodes:
            if price > current_price and (hvn_above is None or price < hvn_above[0]):
                hvn_above = (price, vol)
            if price < current_price and (hvn_below is None or price > hvn_below[0]):
                hvn_below = (price, vol)
        
        return {
            "nodes": [(p, v) for p, v in zip(bin_prices, bin_volumes)],
            "poc": poc_price,
            "hvn": hvn_above[0] if hvn_above else None,
            "hvn_below": hvn_below[0] if hvn_below else None,
            "lvn_count": len(lvn_nodes),
            "current_vs_poc": "above" if current_price > poc_price else "below" if current_price < poc_price else "at",
        }

    def calculate_volatility(self, candles):
        """
        محاسبه نوسان بازار (ATR-based)
        
        High volatility = فرصت سود بالاتر ولی استاپ عریض‌تر
        Low volatility = اسکوییز احتمالی (pump/dump قریب‌الوقوع)
        """
        if len(candles) < 15:
            return {"volatility": "unknown", "atr_pct": 0}
        
        # Calculate ATR
        tr_values = []
        for i in range(1, len(candles)):
            high = candles[i]["high"]
            low = candles[i]["low"]
            prev_close = candles[i-1]["close"]
            tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
            tr_values.append(tr)
        
        atr = np.mean(tr_values[-14:])
        current_price = candles[-1]["close"]
        atr_pct = (atr / current_price * 100) if current_price > 0 else 0
        
        # Volatility regime
        if atr_pct > 3.0:
            vol_regime = "high"
        elif atr_pct > 1.5:
            vol_regime = "normal"
        elif atr_pct > 0.5:
            vol_regime = "low"
        else:
            vol_regime = "very_low"  # Squeeze
        
        return {
            "volatility": vol_regime,
            "atr_pct": round(atr_pct, 2),
            "squeeze": vol_regime == "very_low",
        }

    def analyze(self, symbol_candles, btc_candles):
        """
        تحلیل کامل زمینه بازار
        """
        # 1. BTC Trend
        btc_trend = self.analyze_btc_trend(btc_candles)

        # 2. Market Regime for symbol
        regime = self.calculate_adx(symbol_candles)

        # 3. BTC Correlation
        correlation = self.calculate_correlation(symbol_candles, btc_candles)

        # 4. Market Structure
        structure = self.detect_market_structure(symbol_candles)

        # 5. RSI
        rsi = self.calculate_rsi(symbol_candles, self.rsi_period)

        # 6. Volume Profile
        vol_profile = self.calculate_volume_profile(symbol_candles, self.vp_bins)

        # 7. Volatility Regime
        volatility = self.calculate_volatility(symbol_candles)

        # 8. Combined Analysis
        signals = []
        score_adjustment = 0
        direction_filter = None  # None = no filter, or "LONG"/"SHORT"

        # BTC Trend Filter
        btc_direction = btc_trend["trend"]
        if btc_direction in ["bullish", "weak_bullish"]:
            signals.append(f"🟢 BTC ترند صعودی (+{btc_trend['momentum']:.1f}%)")
            score_adjustment += 5
        elif btc_direction in ["bearish", "weak_bearish"]:
            signals.append(f"🔴 BTC ترند نزولی ({btc_trend['momentum']:.1f}%)")
            score_adjustment -= 5
        else:
            signals.append("⚪ BTC خنثی")

        # Strong BTC trend = filter opposite signals
        if btc_direction == "bullish" and btc_trend["strength"] > 2:
            direction_filter = "LONG"
            signals.append("🚨 سیگنال SHORT فیلتر شد (BTC قوی صعودی)")
        elif btc_direction == "bearish" and btc_trend["strength"] > 2:
            direction_filter = "SHORT"
            signals.append("🚨 سیگنال LONG فیلتر شد (BTC قوی نزولی)")

        # Correlation Filter
        corr = correlation["correlation"]
        if corr > 0.7:
            signals.append(f"🔗 همبستگی قوی با BTC ({corr:.2f}) - جهت باید هماهنگ باشه")
            if btc_direction == "bullish":
                direction_filter = "LONG"
            elif btc_direction == "bearish":
                direction_filter = "SHORT"
        elif corr > 0.3:
            signals.append(f"🔗 همبستگی متوسط با BTC ({corr:.2f})")
        elif corr < -0.3:
            signals.append(f"🔀 واگرایی با BTC ({corr:.2f}) - altcoin مستقله")
            score_adjustment += 3

        # Market Regime Filter
        reg = regime["regime"]
        if reg in ["strong_trend_up", "strong_trend_down"]:
            signals.append(f"📈 بازار روند قوی (ADX: {regime['adx']})")
            score_adjustment += 5
        elif reg == "ranging":
            signals.append(f"↔️ بازار رنج (ADX: {regime['adx']}) - فقط ستاپ‌های سوپر قوی")
            score_adjustment -= 10

        # Structure Filter
        struct = structure["structure"]
        if "bullish_bos" in struct:
            signals.append("🚀 Break of Structure صعودی")
            score_adjustment += 5
        elif "bearish_bos" in struct:
            signals.append("🔻 Break of Structure نزولی")
            score_adjustment -= 5
        elif "choch" in struct:
            signals.append(f"⚠️ Change of Character ({struct}) - احتمال برگشت")
            score_adjustment -= 3

        # RSI Analysis
        rsi_val = rsi["rsi"]
        rsi_sig = rsi["signal"]
        if rsi_sig == "overbought":
            signals.append(f"🔴 RSI اشباع خرید: {rsi_val:.0f} (احتمال برگشت نزولی)")
            score_adjustment -= 5
        elif rsi_sig == "oversold":
            signals.append(f"🟢 RSI اشباع فروش: {rsi_val:.0f} (احتمال برگشت صعودی)")
            score_adjustment += 5
        elif rsi_sig == "bullish":
            signals.append(f"🟢 RSI صعودی: {rsi_val:.0f}")
            score_adjustment += 2
        elif rsi_sig == "bearish":
            signals.append(f"🔴 RSI نزولی: {rsi_val:.0f}")
            score_adjustment -= 2

        # Volume Profile
        poc = vol_profile.get("poc")
        current_price = symbol_candles[-1]["close"] if symbol_candles else 0
        if poc and current_price:
            poc_dist = abs(current_price - poc) / current_price * 100
            vs_poc = vol_profile.get("current_vs_poc", "")
            if vs_poc == "above":
                signals.append(f"📊 قیمت بالای POC ({poc_dist:.1f}% بالاتر) - تمایل صعودی")
                score_adjustment += 2
            elif vs_poc == "below":
                signals.append(f"📊 قیمت زیر POC ({poc_dist:.1f}% پایین‌تر) - تمایل نزولی")
                score_adjustment -= 2
            
            # HVN as S/R
            hvn = vol_profile.get("hvn")
            hvn_below = vol_profile.get("hvn_below")
            if hvn:
                signals.append(f"📊 HVN مقاومت: {hvn:.4f}")
            if hvn_below:
                signals.append(f"📊 HVN حمایت: {hvn_below:.4f}")

        # Volatility Regime
        vol_reg = volatility["volatility"]
        atr_pct = volatility["atr_pct"]
        if vol_reg == "high":
            signals.append(f"⚡ نوسان بالا (ATR: {atr_pct:.1f}%) - استاپ عریض‌تر لازمه")
        elif vol_reg == "very_low" or volatility.get("squeeze"):
            signals.append(f"🔥 اسکوییز نوسان (ATR: {atr_pct:.1f}%) - پمپ/دامپ قریب‌الوقوع!")

        return {
            "btc_trend": btc_trend,
            "regime": regime,
            "correlation": correlation,
            "structure": structure,
            "rsi": rsi,
            "volume_profile": vol_profile,
            "volatility": volatility,
            "signals": signals,
            "score_adjustment": score_adjustment,
            "direction_filter": direction_filter,
            "context_score": max(0, min(100, 50 + score_adjustment)),
        }

    def _calculate_ema(self, values, period):
        """محاسبه EMA"""
        if len(values) < period:
            return []
        multiplier = 2 / (period + 1)
        ema = [np.mean(values[:period])]
        for i in range(period, len(values)):
            ema.append(values[i] * multiplier + ema[-1] * (1 - multiplier))
        return ema
