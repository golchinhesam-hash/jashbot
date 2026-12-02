# رفع مشکل دیپلوی Render — قدم به قدم

## مشکل
سرویس Render روی کامیت قدیمی `d9ba62b` گیر کرده (۳۳ کامیت عقب).
`autoDeploy` کار نمی‌کند چون وب‌هوک GitHub قطع شده.

---

## راه ۱ (سریع‌ترین): از داشبورد

1. برو به https://dashboard.render.com
2. روی سرویس **`crypto-signal-bot-8i1q`** کلیک کن
3. تب **Settings** → بخش **Build & Deploy**
4. **Start Command** را عوض کن به این مقدار:
   ```
   gunicorn wsgi:app --workers 1 --threads 2 --timeout 120 --bind 0.0.0.0:$PORT
   ```
   سپس **Save Changes**
5. همان صفحه → **GitHub Connected** → روی **Reconnect** بزن و ریپازیتوری `jashbot` را دوباره وصل کن
6. برگرد به بالای صفحه → **Manual Deploy** → **Clear build cache & deploy**
7. صبر کن ~۳ تا ۵ دقیقه

### چطوری بفهمم درست شد؟
این آدرس را باز کن:
https://crypto-signal-bot-8i1q.onrender.com/

باید این فیلدها را ببینی:
```json
{
  "version": "1h-master-2026.12.01",
  "engine": "1H_MASTER",
  "publish_enabled": false
}
```

اگر `version` را دیدی → **کد جدید بالاست**. اگر فقط `"bot":"running"` دیدی → هنوز قدیمی است.

---

## قدم آخر: روشن کردن انتشار

بعد از اینکه `version` را دیدی، برو به:

**Settings → Environment → Add Environment Variable**

| Key | Value |
|---|---|
| `PUBLISH_ENABLED` | `true` |

**Save** → **Manual Deploy** (بدون پاک کردن کش این بار).

**مهم:** قبل از این کار بات را در کانال JASHUVA ادمین کن (با دسترسی ارسال پیام)، وگرنه ارسال خطا می‌دهد.

---

## راه ۲: با API (اگر کلید API داری)

اگر از https://dashboard.render.com/u/settings#api-keys یک کلید API گرفتی، این را اجرا کن:

```bash
export RENDER_API_KEY=rnd_xxxxxxxxxxxx
export SERVICE_ID=srv-xxxxxxxxxxxx   # از URL سرویس در داشبورد

# ۱. اصلاح Start Command
curl -X PATCH "https://api.render.com/v1/services/$SERVICE_ID" \
  -H "Authorization: Bearer $RENDER_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"serviceDetails":{"envSpecificDetails":{"buildCommand":"pip install -r requirements.txt","startCommand":"gunicorn wsgi:app --workers 1 --threads 2 --timeout 120 --bind 0.0.0.0:$PORT"}}}'

# ۲. تریگر دیپلوی
curl -X POST "https://api.render.com/v1/services/$SERVICE_ID/deploys" \
  -H "Authorization: Bearer $RENDER_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"clearCache":"clear"}'

# ۳. ست کردن PUBLISH_ENABLED
curl -X PUT "https://api.render.com/v1/services/$SERVICE_ID/env-vars" \
  -H "Authorization: Bearer $RENDER_API_KEY" \
  -H "Content-Type: application/json" \
  -d '[{"key":"PUBLISH_ENABLED","value":"true"}]'
```

---

## راه ۳: دیپلوی روی سرور دیگر (اگر Render را رها کردی)

بات به `PORT` گوش می‌دهد و با گانیکورن اجرا می‌شود، پس روی هر سرویسی کار می‌کند:
- **Railway** → Deploy from GitHub، همان `Procfile` اجرا می‌شود
- **Koyeb** → Docker یا buildpack پایتون
- **VPS** → `pip install -r requirements.txt && gunicorn wsgi:app --bind 0.0.0.0:8080`

متغیرهای محیطی لازم:
```
TELEGRAM_BOT_TOKEN=8763890105:AAGbAQgr75k_kIGU7qgKrdNNo9aPFcqqtC8
TELEGRAM_CHANNEL_ID=-1004299198991
PUBLISH_ENABLED=true
```
