# رفع دیپلوی Render — ساده‌ترین مسیر

## وضعیت الان
- سرور Render روشنه ولی **کد قدیمی** (۳۳ کامیت عقب) اجرا می‌شه.
- بات از کانال بیرون شده → اسپمی نیست. ✅
- کد جدید روی GitHub آماده است و با `PUBLISH_ENABLED` قفل ایمنی داره.

---

# 🟢 راه ۱ — فقط همین ۴ کلیک

### کلیک ۱
این لینک رو باز کن:
**https://dashboard.render.com/web/srv-crypto-signal-bot-8i1q**

> اگه باز نشد: https://dashboard.render.com → روی سرویس `crypto-signal-bot-8i1q` کلیک کن

### کلیک ۲ — Reconnect GitHub
توی صفحه سرویس، بالای صفحه دنبال این بگرد:
> ⚠️ **This service is connected to a repository that is no longer available** یا **GitHub** 
> یا توی تب **Settings** → **Build & Deploy** → بخش **Source Code** → دکمه **Edit** / **Reconnect**

روی **Reconnect** بزن → ریپازیتوری `golchinhesam-hash/jashbot` رو انتخاب کن → **Save**.

### کلیک ۳ — Deploy
بالای صفحه سرویس، دکمه آبی **Manual Deploy** رو بزن → گزینه **Clear build cache & deploy** رو انتخاب کن.

### کلیک ۴ — صبر
۳ تا ۵ دقیقه صبر کن. بعد این آدرس رو باز کن:

**https://crypto-signal-bot-8i1q.onrender.com/**

---

## ✅ چطوری بفهمم درست شد؟

اگه این رو دیدی → **کد جدید بالاست**:
```json
{
  "version": "1h-master-2026.12.01",
  "engine": "1H_MASTER",
  "publish_enabled": false
}
```

اگه هنوز این رو دیدی → **دیپلوی نشده**:
```json
{"bot":"running","message":"Crypto Signal Bot is active 24/7"}
```

> **`startCommand` رو دیگه لازم نیست عوض کنی.** `render.yaml` و `Procfile` هر دو الان gunicorn دارند — Render با اولین دیپلوی از ریپو، خودش درست می‌خونه.

---

# 🟢 قدم آخر — روشن کردن انتشار (فقط بعد از دیدن `version`)

### الف) بات رو دوباره به کانال اضافه کن
توی تلگرام → کانال **JASHUVA** → تنظیمات → **Administrators** → **Add Administrator** → `@shadowdiscovey_bot` → تیک **Post Messages** → **Save**

### ب) کلید را ست کن
Render → سرویس → تب **Environment** → **Add Environment Variable**:

| Key | Value |
|---|---|
| `PUBLISH_ENABLED` | `true` |

**Save Changes** → **Manual Deploy** (این بار **بدون** پاک کردن کش).

---

# 🔴 راه ۲ — اگه Render کاملاً خرابه

## گزینه الف: سرور جدید Render (سریع، ۳ دقیقه)

1. https://dashboard.render.com/select-repo?type=web
2. ریپازیتوری `jashbot` رو انتخاب کن → **Connect**
3. تنظیمات:
   - **Name:** `jashbot-v2`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn wsgi:app --workers 1 --threads 2 --timeout 120 --bind 0.0.0.0:$PORT`
   - **Plan:** Free
4. **Environment Variables:**
   ```
   TELEGRAM_BOT_TOKEN = 8763890105:AAGbAQgr75k_kIGU7qgKrdNNo9aPFcqqtC8
   TELEGRAM_CHANNEL_ID = -1004299198991
   PUBLISH_ENABLED = true
   ```
5. **Create Web Service**

آدرس جدیدت می‌شه `https://jashbot-v2.onrender.com`.

## گزینه ب: Railway (همون ۳ دقیقه)

1. https://railway.app/new → **Deploy from GitHub repo** → `jashbot`
2. Railway خودش `Procfile` رو می‌خونه — هیچ تنظیمی لازم نیست
3. تب **Variables** → همون سه متغیر بالا رو اضافه کن
4. تب **Settings** → **Generate Domain**

---

# ⚠️ نکته مهم درباره «بررسی خودکار»

هر وقت خواستی چک کنی بات زنده است یا نه، فقط این آدرس رو باز کن و دنبال `"version"` بگرد. اگه نبود، یعنی دیپلوی جدید نیست.
