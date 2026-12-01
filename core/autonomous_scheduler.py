# -*- coding: utf-8 -*-
"""
Autonomous Signal Scheduler
سیستم خودکار اسکن و ارسال سیگنال
بدون نیاز به /start یا هیچ دستوری

بهبود‌ها:
- اسکن همزمان با ThreadPoolExecutor (سریع‌تر)
- اولویت‌بندی ارزها بر اساس حجم
- فاصله اسکن تطبیقی (سریع‌تر هنگام نوسان بالا)
- ریکاوری با exponential backoff
- ردیابی کیفیت سیگنال
"""

import logging
import time
import threading
import traceback
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

logger = logging.getLogger(__name__)


class AutonomousScheduler:
    """
    زمان‌بند خودکار برای اسکن بازار و ارسال سیگنال
    - اسکن دوره‌ای (پیش‌فرض 8 دقیقه، تطبیقی)
    - اسکن همزمان با ThreadPool
    - اولویت: ارزهای با حجم بالا اول اسکن میشن
    - بررسی سلامت هر 60 ثانیه
    - ریکاوری خودکار با exponential backoff
    """

    def __init__(self, engine, market, telegram_sender):
        self.engine = engine
        self.market = market
        self.telegram_sender = telegram_sender  # تابع ارسال پیام
        self.running = False
        self.scan_thread = None
        self.health_thread = None
        self.last_scan_time = 0
        self.last_signal_time = 0
        self.scan_count = 0
        self.signal_count = 0
        self.error_count = 0
        self.consecutive_errors = 0
        self.backoff_seconds = 60  # Initial backoff

        # Adaptive scan interval
        self.adaptive_interval = None
        self.last_volatility = "normal"

        # Signal quality tracking
        self.signal_history_log = []  # Last 50 signals for analysis
        self.max_history = 50

        # Top symbols cache (refreshed each scan)
        self.top_symbols = []

        # Thread pool for concurrent scanning
        self.max_workers = 8  # Concurrent API calls

        # رهگیری واقعی سیگنال‌ها (وین ریت بر اساس TP1/استاپ واقعی)
        try:
            from core.signal_tracker import SignalTracker
            self.tracker = SignalTracker()
        except Exception:
            self.tracker = None

    def start(self):
        """شروع سیستم خودکار - بدون نیاز به هیچ دستوری"""
        if self.running:
            logger.info("سیستم خودکار قبلاً ران هست")
            return

        self.running = True
        logger.info("🚀 شروع سیستم خودکار - Autonomous Mode Activated (Enhanced)")

        # ارسال پیام راه‌اندازی به کانال
        self._send_startup_message()

        # شروع ترد اسکن
        self.scan_thread = threading.Thread(target=self._scan_loop, daemon=True)
        self.scan_thread.start()

        # شروع ترد سلامت
        self.health_thread = threading.Thread(target=self._health_loop, daemon=True)
        self.health_thread.start()

        logger.info("✅ تمام تردها شروع شدن - بات کاملاً خودکاره!")

    def stop(self):
        """توقف سیستم"""
        self.running = False
        logger.info("سیستم خودکار متوقف شد")

    def _send_startup_message(self):
        """پیام راه‌اندازی به کانال"""
        from config import SCAN_INTERVAL
        msg = (
            "🤖 **بات سیگنال کریپتو - راه‌اندازی شد (Enhanced v2)**\n\n"
            "✅ سیستم کاملاً خودکار فعال شد\n"
            "📊 9 سیستم تحلیل پیشرفته در حال کار\n"
            f"⏱️ فاصله اسکن: تطبیقی (پایه: {SCAN_INTERVAL // 60} دقیقه)\n"
            "🌐 کریپتو 24/7 - هیچ محدودیت ساعتی\n\n"
            "🎯 سیستم‌ها:\n"
            "  1️⃣ Order Flow (با CVD واقعی Futures)\n"
            "  2️⃣ Liquidity Scanner\n"
            "  3️⃣ Whale Scanner + Whale Hunter\n"
            "  4️⃣ Pre-Movement Detector\n"
            "  5️⃣ ZoneHunter (Triple SuperTrend + VWAP)\n"
            "  6️⃣ Order Flow Matrix PRO (Multi-TF)\n"
            "  7️⃣ Market Context (BTC + ADX + RSI + Vol Profile)\n"
            "  8️⃣ Funding/OI (Long/Short Ratio + OI Change)\n"
            "  9️⃣ ICT Strategy (FVG + OB + BOS/CHoCH)\n\n"
            "⚡ اسکن همزمان با ThreadPool\n"
            "⚡ اولویت: ارزهای پرحجم اول اسکن میشن\n"
            "⚡ سیگنال‌ها خودکار ارسال میشن!"
        )
        try:
            self.telegram_sender(msg)
        except Exception as e:
            logger.error(f"خطا در ارسال پیام راه‌اندازی: {e}")

    def _scan_loop(self):
        """حلقه اصلی اسکن - با فاصله تطبیقی"""
        from config import SCAN_INTERVAL

        # اسکن اولیه با کمی تأخیر
        time.sleep(5)

        while self.running:
            try:
                # اول سیگنال‌های باز رو با قیمت واقعی آپدیت کن
                if self.tracker:
                    try:
                        self.tracker.update(self.market)
                    except Exception as _ue:
                        logger.debug(f"tracker.update ناموفق: {_ue}")

                self._do_single_scan()
                self.consecutive_errors = 0
                self.backoff_seconds = 60  # Reset backoff on success
            except Exception as e:
                self.error_count += 1
                self.consecutive_errors += 1
                logger.error(f"❌ خطا در اسکن #{self.scan_count}: {e}")
                logger.error(traceback.format_exc())

                # Exponential backoff
                if self.consecutive_errors >= 3:
                    self.backoff_seconds = min(self.backoff_seconds * 2, 300)
                    logger.warning(
                        f"⚠️ {self.consecutive_errors} خطای پشت سرهم - "
                        f"صبر {self.backoff_seconds} ثانیه (exponential backoff)"
                    )
                    time.sleep(self.backoff_seconds)
                elif self.consecutive_errors >= 5:
                    logger.warning("⚠️ 5 خطای پشت سرهم - 60 ثانیه صبر اضافی")
                    time.sleep(60)
                    self.consecutive_errors = 0

            # فاصله تطبیقی تا اسکن بعدی
            sleep_time = self._get_adaptive_interval()
            logger.info(f"⏳ صبر {sleep_time} ثانیه تا اسکن بعدی (adaptive)...")
            time.sleep(sleep_time)

    def _get_adaptive_interval(self):
        """
        فاصله اسکن تطبیقی
        - نوسان بالا = اسکن سریع‌تر (4 دقیقه)
        - نوسان عادی = فاصله استاندارد (8 دقیقه)
        - نوسان پایین = اسکن آرام‌تر (10 دقیقه)
        """
        from config import SCAN_INTERVAL

        if self.adaptive_interval:
            return self.adaptive_interval

        # Check BTC volatility for adaptive interval
        try:
            btc_candles = self.market.get_candles_enhanced("BTCUSDT", "1h", 20)
            if btc_candles and len(btc_candles) >= 15:
                # Calculate recent volatility
                recent_closes = [c["close"] for c in btc_candles[-5:]]
                avg_close = sum(c["close"] for c in btc_candles[-15:])
                if avg_close > 0:
                    recent_change = abs(recent_closes[-1] - recent_closes[0]) / recent_closes[0] * 100
                    if recent_change > 3.0:
                        # High volatility - scan faster
                        self.adaptive_interval = max(240, SCAN_INTERVAL // 2)  # 4 min
                        self.last_volatility = "high"
                        logger.info(f"⚡ نوسان بالا ({recent_change:.1f}%) - اسکن سریع: {self.adaptive_interval}s")
                    elif recent_change < 0.5:
                        # Low volatility - scan slower
                        self.adaptive_interval = SCAN_INTERVAL + 120  # 10 min
                        self.last_volatility = "low"
                        logger.info(f"😴 نوسان پایین ({recent_change:.1f}%) - اسکن آرام: {self.adaptive_interval}s")
                    else:
                        self.adaptive_interval = SCAN_INTERVAL
                        self.last_volatility = "normal"
                else:
                    self.adaptive_interval = SCAN_INTERVAL
            else:
                self.adaptive_interval = SCAN_INTERVAL
        except Exception:
            self.adaptive_interval = SCAN_INTERVAL

        return self.adaptive_interval

    def _do_single_scan(self):
        """انجام یه دور اسکن کامل با اسکن همزمان"""
        self.scan_count += 1
        self.last_scan_time = time.time()
        self.adaptive_interval = None  # Reset for re-evaluation

        logger.info(f"🔍 اسکن #{self.scan_count} شروع شد ({datetime.now().strftime('%H:%M:%S')})")

        # دریافت لیست ارزها
        symbols = self.market.get_usdt_symbols()
        if not symbols:
            logger.warning("هیچ ارزی یافت نشد!")
            return

        total = len(symbols)
        logger.info(f"📊 {total} ارز برای اسکن")

        # مرحله 1: Quick Scan همزمان (ThreadPool)
        candidates = []
        scanned = 0
        scan_start = time.time()

        def quick_scan_task(sym_info):
            """تسک اسکن سریع برای ThreadPool"""
            if not self.running:
                return None
            symbol = sym_info["symbol"]
            base = sym_info["base"]
            is_shitcoin = sym_info.get("is_shitcoin", False)

            if not self.engine.should_send_signal(symbol):
                return None

            try:
                result = self.engine.quick_scan(symbol, base, is_shitcoin=is_shitcoin)
                if result:
                    _, _, _, quick_score, direction = result
                    if direction != "NEUTRAL" or quick_score >= 55:
                        return (result, sym_info, quick_score)
            except Exception as e:
                logger.debug(f"خطا در quick_scan {symbol}: {e}")
            return None

        # Use ThreadPoolExecutor for concurrent quick scans
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {
                executor.submit(quick_scan_task, sym_info): sym_info
                for sym_info in symbols
            }
            for future in as_completed(futures):
                if not self.running:
                    break
                result = future.result()
                if result:
                    candidates.append(result)
                    scanned += 1

        scan_duration = time.time() - scan_start
        logger.info(
            f"✅ Quick scan: {scanned} ارز در {scan_duration:.1f}s → {len(candidates)} کاندید"
        )

        # مرتب‌سازی کاندیدها بر اساس امتیاز (بالاترین اول)
        candidates.sort(key=lambda x: x[2], reverse=True)

        # مرحله 2: Deep Scan (همزمان، محدود به top کاندیدها)
        # فقط top 15 کاندید رو deep scan کن (جلوگیری از API spam)
        max_deep_scans = min(15, len(candidates))
        top_candidates = candidates[:max_deep_scans]

        found_signals = []

        def deep_scan_task(candidate):
            """تسک اسکن عمیق برای ThreadPool"""
            if not self.running:
                return None
            result, sym_info, _ = candidate
            symbol = sym_info["symbol"]
            base = sym_info["base"]
            is_shitcoin = sym_info.get("is_shitcoin", False)

            try:
                signal = self.engine.scan_symbol(symbol, base, is_shitcoin=is_shitcoin)
                if signal and signal.get("direction") != "NEUTRAL":
                    self.engine.mark_signal_sent(symbol)
                    return signal
            except Exception as e:
                logger.error(f"خطا در deep scan {symbol}: {e}")
            return None

        # Deep scan with limited concurrency (3 workers to avoid API rate limits)
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = {
                executor.submit(deep_scan_task, cand): cand
                for cand in top_candidates
            }
            for future in as_completed(futures):
                if not self.running:
                    break
                signal = future.result()
                if signal:
                    found_signals.append(signal)

        # مرتب‌سازی سیگنال‌ها بر اساس امتیاز
        found_signals.sort(key=lambda s: s.get("score", 0), reverse=True)

        # ارسال سیگنال‌ها
        if found_signals:
            logger.info(f"🎯 {len(found_signals)} سیگنال یافت شد!")
            for signal in found_signals:
                try:
                    msg = self.engine.format_signal_message(signal)
                    if msg:
                        self.telegram_sender(msg)
                        self.signal_count += 1
                        self.last_signal_time = time.time()
                        # ثبت برای محاسبه وین ریت واقعی
                        try:
                            self.tracker.record(signal)
                        except Exception as _te:
                            logger.debug(f"tracker.record ناموفق: {_te}")
                        self.signal_history_log.append({
                            "symbol": signal.get("symbol"),
                            "direction": signal.get("direction"),
                            "score": signal.get("score"),
                            "time": time.time(),
                        })
                        # Trim history
                        if len(self.signal_history_log) > self.max_history:
                            self.signal_history_log = self.signal_history_log[-self.max_history:]
                        logger.info(f"📨 سیگنال {signal.get('symbol')} ({signal.get('direction')}) ارسال شد")
                        time.sleep(2)  # فاصله بین ارسال‌ها
                except Exception as e:
                    logger.error(f"خطا در ارسال سیگنال: {e}")
        else:
            logger.info("⚪ هیچ سیگنالی یافت نشد")

        total_duration = time.time() - scan_start
        logger.info(
            f"📊 اسکن #{self.scan_count} کامل شد در {total_duration:.1f}s: "
            f"{scanned} ارز → {len(candidates)} کاندید → {len(found_signals)} سیگنال"
        )

    def _health_loop(self):
        """حلقه سلامت - هر 60 ثانیه چک می‌کنه"""
        while self.running:
            time.sleep(60)
            if not self.running:
                break

            try:
                self._check_health()
            except Exception as e:
                logger.error(f"خطا در چک سلامت: {e}")

    def _check_health(self):
        """چک کردن سلامت سیستم"""
        now = time.time()
        time_since_scan = now - self.last_scan_time
        time_since_signal = now - self.last_signal_time

        # Signal quality stats
        recent_signals = self.signal_history_log[-10:]
        avg_score = sum(s["score"] for s in recent_signals) / len(recent_signals) if recent_signals else 0

        status = (
            f"💓 Health Check | "
            f"اسکن‌ها: {self.scan_count} | "
            f"سیگنال‌ها: {self.signal_count} | "
            f"خطاها: {self.error_count} | "
            f"میانگین امتیاز: {avg_score:.0f} | "
            f"نوسان: {self.last_volatility} | "
            f"آخرین اسکن: {int(time_since_scan // 60)}m ago"
        )
        logger.info(status)

        # هشدار اگه خیلی وقته اسکن نشده
        from config import SCAN_INTERVAL
        if time_since_scan > SCAN_INTERVAL * 3:
            logger.warning(f"⚠️ {int(time_since_scan // 60)} دقیقه از آخرین اسکن گذشته!")
            self._send_alert(
                f"⚠️ **هشدار سلامت**\n\n"
                f"⏰ {int(time_since_scan // 60)} دقیقه از آخرین اسکن گذشته!\n"
                f"🔧 در حال ریکاوری..."
            )

    def _send_alert(self, message):
        """ارسال هشدار مدیریتی"""
        try:
            self.telegram_sender(message)
        except Exception as e:
            logger.error(f"خطا در ارسال هشدار: {e}")
