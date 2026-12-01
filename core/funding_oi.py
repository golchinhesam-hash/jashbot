# -*- coding: utf-8 -*-
"""
Funding Rate + Open Interest Analyzer
تحلیل نرخ فاندینگ و حجم باز برای تشخیص sentiment بازار

نرخ فاندینگ بالای مثبت = لانگ‌ها بیش از حد شلوغن = احتمال dump
نرخ فاندینگ منفی زیاد = شورت‌ها بیش از حد شلوغن = احتمال pump

بهبود‌ها:
- Open Interest change rate (rising/falling OI)
- Long/Short ratio از top traders (نهنگ‌ها)
- OI + Price divergence detection
"""

import logging
import requests

logger = logging.getLogger(__name__)


class FundingOIAnalyzer:
    """
    تحلیل Funding Rate و Open Interest
    برای فیلتر کردن سیگنال‌هایی که برخلاف sentiment هستن
    """

    def __init__(self):
        self.base_url = "https://fapi.binance.com"  # Futures API
        self.data_url = "https://data-api.binance.vision"
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "CryptoSignalBot/2.0",
            "Accept": "application/json",
        })

    def get_funding_rate(self, symbol):
        """
        گرفتن آخرین نرخ فاندینگ
        """
        try:
            url = f"{self.base_url}/fapi/v1/premiumIndex"
            resp = requests.get(url, params={"symbol": symbol}, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "funding_rate": float(data.get("lastFundingRate", 0)),
                    "mark_price": float(data.get("markPrice", 0)),
                    "index_price": float(data.get("indexPrice", 0)),
                }
        except Exception as e:
            logger.error(f"Funding rate error for {symbol}: {e}")
        return None

    def get_open_interest(self, symbol):
        """
        گرفتن Open Interest
        """
        try:
            url = f"{self.base_url}/fapi/v1/openInterest"
            resp = requests.get(url, params={"symbol": symbol}, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "open_interest": float(data.get("openInterest", 0)),
                }
        except Exception as e:
            logger.error(f"Open interest error for {symbol}: {e}")
        return None

    def get_funding_history(self, symbol, limit=3):
        """
        گرفتن تاریخچه نرخ فاندینگ (آخرین 3 دوره)
        """
        try:
            url = f"{self.base_url}/fapi/v1/fundingRate"
            resp = requests.get(url, params={"symbol": symbol, "limit": limit}, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                rates = [float(d["fundingRate"]) for d in data]
                return {
                    "rates": rates,
                    "avg": sum(rates) / len(rates) if rates else 0,
                    "trend": "increasing" if rates and rates[-1] > rates[0] else "decreasing",
                }
        except Exception as e:
            logger.error(f"Funding history error for {symbol}: {e}")
        return None

    def get_open_interest_history(self, symbol, period="1h", limit=12):
        """
        گرفتن تاریخچه Open Interest (آخرین 12 ساعت)
        برای محاسبه نرخ تغییر OI
        """
        try:
            url = f"{self.base_url}/futures/data/openInterestHist"
            resp = self.session.get(url, params={
                "symbol": symbol, "period": period, "limit": limit
            }, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                oi_values = [float(d.get("sumOpenInterest", 0)) for d in data]
                return {
                    "values": oi_values,
                    "current": oi_values[-1] if oi_values else 0,
                    "previous": oi_values[0] if oi_values else 0,
                    "change_pct": ((oi_values[-1] - oi_values[0]) / oi_values[0] * 100) if oi_values and oi_values[0] > 0 else 0,
                    "trend": "rising" if len(oi_values) >= 2 and oi_values[-1] > oi_values[0] else "falling",
                }
        except Exception as e:
            logger.debug(f"OI history error for {symbol}: {e}")
        return None

    def get_top_trader_long_short_ratio(self, symbol, period="1h", limit=1):
        """
        دریافت نسبت Long/Short از top traders (نهنگ‌ها)
        این مهم‌تر از متوسط کاربراست
        """
        try:
            url = f"{self.base_url}/futures/data/topLongShortAccountRatio"
            resp = self.session.get(url, params={
                "symbol": symbol, "period": period, "limit": limit
            }, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                if data:
                    return {
                        "long_short_ratio": float(data[0].get("longShortRatio", 1)),
                        "long_pct": float(data[0].get("longAccount", 0)) * 100,
                        "short_pct": float(data[0].get("shortAccount", 0)) * 100,
                    }
        except Exception as e:
            logger.debug(f"Top trader L/S ratio خطا {symbol}: {e}")
        return None

    def get_global_long_short_ratio(self, symbol, period="1h", limit=1):
        """
        دریافت نسبت Long/Short کل کاربران
        """
        try:
            url = f"{self.base_url}/futures/data/globalLongShortAccountRatio"
            resp = self.session.get(url, params={
                "symbol": symbol, "period": period, "limit": limit
            }, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                if data:
                    return {
                        "long_short_ratio": float(data[0].get("longShortRatio", 1)),
                        "long_pct": float(data[0].get("longAccount", 0)) * 100,
                        "short_pct": float(data[0].get("shortAccount", 0)) * 100,
                    }
        except Exception as e:
            logger.debug(f"Global L/S ratio خطا {symbol}: {e}")
        return None

    def analyze(self, symbol):
        """
        تحلیل کامل Funding + OI + Long/Short Ratio
        
        سیگنال‌های ترکیبی:
        - Funding بالا + OI rising = لانگ‌ها دارن زیاد میشن → SHORT
        - Funding منفی + OI rising = شورت‌ها دارن زیاد میشن → LONG
        - OI falling = پوزیشن‌ها بسته میشن → ترند ضعیف میشه
        - Top traders L/S > 2 = نهنگ‌ها لانگ → تایید LONG
        """
        funding = self.get_funding_rate(symbol)
        oi = self.get_open_interest(symbol)
        oi_history = self.get_open_interest_history(symbol)
        history = self.get_funding_history(symbol)
        top_trader_ls = self.get_top_trader_long_short_ratio(symbol)
        global_ls = self.get_global_long_short_ratio(symbol)

        if not funding:
            return {"status": "no_data", "score": 50, "signals": [], "direction_filter": None}

        rate = funding["funding_rate"]
        signals = []
        score_adjustment = 0
        direction_filter = None

        # === Funding Rate Analysis ===
        if rate > 0.001:  # > 0.1%
            signals.append(f"🔴 Funding Rate بالا: {rate*100:.3f}% (لانگ‌ها شلوغن)")
            score_adjustment -= 15
            direction_filter = "SHORT"
        elif rate > 0.0005:  # > 0.05%
            signals.append(f"🟠 Funding Rate مثبت: {rate*100:.3f}%")
            score_adjustment -= 8
        elif rate < -0.001:  # < -0.1%
            signals.append(f"🟢 Funding Rate منفی زیاد: {rate*100:.3f}% (شورت‌ها شلوغن)")
            score_adjustment += 15
            direction_filter = "LONG"
        elif rate < -0.0005:  # < -0.05%
            signals.append(f"🔵 Funding Rate منفی: {rate*100:.3f}%")
            score_adjustment += 8
        else:
            signals.append(f"⚪ Funding Rate متعادل: {rate*100:.3f}%")

        # === Funding Trend ===
        if history:
            avg_rate = history["avg"]
            trend = history["trend"]
            if trend == "increasing" and avg_rate > 0.0003:
                signals.append("📈 Funding Rate داره بالا میره - لانگ‌ها دارن زیاد میشن")
                score_adjustment -= 5
            elif trend == "decreasing" and avg_rate < -0.0003:
                signals.append("📉 Funding Rate داره پایین میاد - شورت‌ها دارن زیاد میشن")
                score_adjustment += 5

        # === Open Interest (current) ===
        if oi:
            oi_value = oi["open_interest"]
            signals.append(f"📊 Open Interest: {oi_value:,.0f}")

        # === Open Interest Change Rate ===
        if oi_history:
            oi_change = oi_history["change_pct"]
            oi_trend = oi_history["trend"]
            
            if oi_trend == "rising" and oi_change > 5:
                signals.append(f"📈 OI در حال افزایش: +{oi_change:.1f}% (پوزیشن‌های جدید باز میشن)")
                # Rising OI + positive funding = new longs (bearish)
                if rate > 0.0003:
                    signals.append("⚠️ OI بالا + Funding مثبت = لانگ‌های جدید = خطر dump")
                    score_adjustment -= 5
                # Rising OI + negative funding = new shorts (bullish)
                elif rate < -0.0003:
                    signals.append("🎯 OI بالا + Funding منفی = شورت‌های جدید = احتمال pump")
                    score_adjustment += 5
            elif oi_trend == "falling" and oi_change < -5:
                signals.append(f"📉 OI در حال کاهش: {oi_change:.1f}% (پوزیشن‌ها بسته میشن)")
                score_adjustment -= 3  # Trend weakening

        # === Top Trader Long/Short Ratio ===
        if top_trader_ls:
            ts_ratio = top_trader_ls["long_short_ratio"]
            signals.append(f"🐋 Top Traders L/S: {ts_ratio:.2f} ({top_trader_ls['long_pct']:.0f}%L / {top_trader_ls['short_pct']:.0f}%S)")
            
            if ts_ratio > 2.0:
                signals.append("🟢 نهنگ‌ها به‌شدت لانگ")
                score_adjustment += 8
                if not direction_filter:
                    direction_filter = "LONG"
            elif ts_ratio < 0.5:
                signals.append("🔴 نهنگ‌ها به‌شدت شورت")
                score_adjustment -= 8
                if not direction_filter:
                    direction_filter = "SHORT"
            elif ts_ratio > 1.3:
                score_adjustment += 3
            elif ts_ratio < 0.7:
                score_adjustment -= 3

        # === Global Long/Short Ratio (retail) ===
        if global_ls:
            gl_ratio = global_ls["long_short_ratio"]
            # Retail is usually wrong - contrarian signal
            if gl_ratio > 2.5:
                signals.append(f"👥 رتیل لانگ: {gl_ratio:.2f} (contrarian: SHORT)")
                score_adjustment -= 3
            elif gl_ratio < 0.4:
                signals.append(f"👥 رتیل شورت: {gl_ratio:.2f} (contrarian: LONG)")
                score_adjustment += 3

        return {
            "status": "active",
            "funding_rate": rate,
            "mark_price": funding.get("mark_price"),
            "open_interest": oi.get("open_interest") if oi else None,
            "oi_history": oi_history,
            "funding_history": history,
            "top_trader_ls": top_trader_ls,
            "global_ls": global_ls,
            "signals": signals,
            "score_adjustment": score_adjustment,
            "direction_filter": direction_filter,
            "sentiment_score": max(0, min(100, 50 + score_adjustment)),
        }
