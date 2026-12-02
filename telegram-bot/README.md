# Jetkassa Telegram botu

## Nə dəyişdi

- **SQLite bazası (`bot.db`)**: restartdan sonra sorğular və yarımçıq addımlar itmir.
- **Xəta idarəsi**: müştəri botu bloklasa belə bot çökmür, düymələr ilişmir.
- **Admin yoxlaması**: düymələri yalnız `ADMIN_ID` basa bilər, eyni sorğu iki dəfə təsdiqlənmir.
- **Yoxlamalar**: çıxarış kodu boş/şəkil/stiker ola bilməz, yalnız hərf və rəqəm.
- **Yeni əmrlər**: `/cancel` (müştəri sorğunu ləğv edir), `/gozleyen` (admin: təsdiqlənməmiş sorğuları yenidən göstərir).
- **Kart nömrəsi**: təsdiqdən sonra bazada yalnız son 4 rəqəm saxlanılır.
- **Token** kodda yox, `.env` faylındadır.
- **systemd servisi**: server restart olanda və ya bot çökəndə avtomatik yenidən başlayır.

## Serverdə quraşdırma (Debian 13, root kimi)

```bash
# 1. Köhnə botu dayandır
pkill -f "python3 bot.py"

# 2. Lazımi paketlər
apt update && apt install -y git python3-venv

# 3. Kodu yüklə
git clone -b claude/beautiful-hypatia-h9uh1m --depth 1 \
  https://github.com/brainsecond087-spec/5sb-videos.git /opt/jetkassa-bot
cd /opt/jetkassa-bot/telegram-bot

# 4. Virtual mühit (Debian 13-də sistemə pip install qadağandır)
python3 -m venv venv
venv/bin/pip install -r requirements.txt

# 5. Tokeni yaz
cp .env.example .env
nano .env            # TOKEN_BURAYA yerinə real tokeni yaz, saxla
chmod 600 .env

# 6. Servisi qur və işə sal
cp jetkassa-bot.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now jetkassa-bot
```

## Gündəlik əmrlər

```bash
systemctl status jetkassa-bot      # işləyirmi?
journalctl -u jetkassa-bot -f      # canlı loglar
systemctl restart jetkassa-bot     # yenidən başlat
```

## Yeniləmə (kodda dəyişiklik olanda)

```bash
cd /opt/jetkassa-bot && git pull && systemctl restart jetkassa-bot
```

## Qeyd

- Admin hesabı botda ən azı bir dəfə `/start` yazmalıdır, yoxsa sorğular ona çatmır.
- `.env` və `bot.db` heç vaxt GitHub-a yüklənmir (`.gitignore`-dadır).
