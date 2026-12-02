#!/bin/bash
# Jetkassa botunu bir əmrlə quraşdırır / yeniləyir.
set -e

DIR=/opt/jetkassa-bot
BRANCH=claude/beautiful-hypatia-h9uh1m
REPO=https://github.com/brainsecond087-spec/5sb-videos.git

echo ">>> Köhnə bot dayandırılır..."
pkill -f "python3 bot.py" 2>/dev/null || true

echo ">>> Paketlər quraşdırılır..."
apt-get update -qq
apt-get install -y -qq git python3-venv >/dev/null

echo ">>> Kod yüklənir..."
if [ -d "$DIR/.git" ]; then
  git -C "$DIR" pull -q
else
  git clone -q -b "$BRANCH" --depth 1 "$REPO" "$DIR"
fi
cd "$DIR/telegram-bot"

python3 -m venv venv
venv/bin/pip install -q -r requirements.txt

if [ ! -f .env ] || grep -q "TOKEN_BURAYA" .env; then
  echo ""
  read -r -p ">>> Bot tokenini yapışdır və Enter bas: " TOKEN < /dev/tty
  printf 'BOT_TOKEN=%s\nADMIN_ID=6486909044\n' "$TOKEN" > .env
  chmod 600 .env
fi

cp jetkassa-bot.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable -q jetkassa-bot
systemctl restart jetkassa-bot
sleep 3

if systemctl is-active -q jetkassa-bot; then
  echo ""
  echo "✅ HAZIRDIR! Bot işləyir. Telegram-da yoxla."
else
  echo ""
  echo "❌ Bot işə düşmədi. Aşağıdakı yazını Claude-a göndər:"
  journalctl -u jetkassa-bot -n 20 --no-pager
fi
