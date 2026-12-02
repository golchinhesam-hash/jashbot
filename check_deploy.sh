#!/bin/bash
# وضعیت بات را چک می‌کند: نسخه دیپلوی‌شده + روشن بودن انتشار
URL="https://crypto-signal-bot-8i1q.onrender.com/"
R=$(curl -sS --max-time 25 "$URL" 2>/dev/null)
echo "پاسخ سرور: $R"
case "$R" in
  *1h-master*) echo "✅ کد جدید دیپلوی شده" ;;
  *) echo "❌ هنوز کد قدیمی است — دیپلوی نشده" ;;
esac
case "$R" in
  *'"publish_enabled":true'*) echo "✅ انتشار روشن است" ;;
  *'"publish_enabled":false'*) echo "🔒 انتشار خاموش است (بات ساکت)" ;;
esac
