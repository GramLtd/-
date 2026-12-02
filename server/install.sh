#!/usr/bin/env bash
# LarpGram installer for Ubuntu 22.04/24.04. Run as root from the repo:  sudo bash server/install.sh
# Safe to re-run: keeps existing secrets and data.
set -euo pipefail

TEAMGRAM_REPO="https://github.com/teamgram/teamgram-server.git"
TEAMGRAM_COMMIT="8adf26bc071159c12a62c22ad49625a73e922e79"

DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
say() { echo -e "\n\033[1;36m==> $*\033[0m"; }

[ "$(id -u)" = 0 ] || { echo "Запусти через sudo"; exit 1; }

say "1/7 Swap (нужен для сборки на 4 ГБ RAM)"
if ! swapon --show | grep -q .; then
  fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  echo "swap 4G включён"
else
  echo "swap уже есть"
fi

say "2/7 Docker"
if ! command -v docker >/dev/null; then
  apt-get update -y && apt-get install -y ca-certificates curl git python3
  curl -fsSL https://get.docker.com | sh
fi
apt-get install -y git python3 curl >/dev/null
systemctl enable --now docker

say "3/7 Секреты"
if [ ! -f .env ]; then
  read -rsp "Токен бота от @BotFather (ввод скрыт): " BOT_TOKEN; echo
  read -rsp "Токен DuckDNS (duckdns.org, вверху страницы; ввод скрыт): " DUCKDNS_TOKEN; echo
  read -rp  "Поддомен DuckDNS [larpgram]: " DUCKDNS_DOMAIN; DUCKDNS_DOMAIN=${DUCKDNS_DOMAIN:-larpgram}
  read -rp  "Ключ toncenter.com (необязательно, Enter чтобы пропустить): " TONCENTER_API_KEY
  gen() { openssl rand -hex 24; }
  umask 077
  cat > .env <<ENV
BOT_TOKEN=$BOT_TOKEN
ADMIN_IDS=[5621979673]
API_SECRET=$(gen)
BOT_DB_PASSWORD=$(gen)
MYSQL_ROOT_PASSWORD=$(gen)
MYSQL_PASSWORD=$(gen)
MINIO_ROOT_USER=larpminio
MINIO_ROOT_PASSWORD=$(gen)
TON_WALLET=UQDB2kkG2V_RGV8SClMrJu9bY8EiB-P386hY8w8as_dmFZZU
TONCENTER_API_KEY=$TONCENTER_API_KEY
DUCKDNS_TOKEN=$DUCKDNS_TOKEN
DUCKDNS_DOMAIN=$DUCKDNS_DOMAIN
ENV
  echo ".env создан (права 600)"
else
  echo ".env уже есть, оставляю"
fi
set -a; . ./.env; set +a

say "4/7 DuckDNS ($DUCKDNS_DOMAIN.duckdns.org)"
cat > /usr/local/bin/larpgram-duckdns <<SH
#!/bin/sh
curl -fsS "https://www.duckdns.org/update?domains=$DUCKDNS_DOMAIN&token=$DUCKDNS_TOKEN&ip=" -o /var/log/larpgram-duckdns.log
SH
chmod 700 /usr/local/bin/larpgram-duckdns
echo "*/5 * * * * root /usr/local/bin/larpgram-duckdns" > /etc/cron.d/larpgram-duckdns
/usr/local/bin/larpgram-duckdns && echo " DuckDNS: $(cat /var/log/larpgram-duckdns.log)"

say "5/7 Исходники Teamgram + патч LarpGram"
if [ ! -d teamgram-src/.git ]; then
  git clone "$TEAMGRAM_REPO" teamgram-src
fi
git -C teamgram-src fetch -q origin "$TEAMGRAM_COMMIT" || true
git -C teamgram-src checkout -qf "$TEAMGRAM_COMMIT"
git -C teamgram-src clean -qfd
git -C teamgram-src apply "$DIR/patches/larpgram-teamgram.patch"
python3 configure_teamgram.py teamgram-src/teamgramd/etc2

say "6/7 Файрвол"
if command -v ufw >/dev/null; then
  ufw allow 22/tcp >/dev/null; ufw allow 10443/tcp >/dev/null; ufw allow 5222/tcp >/dev/null
  ufw --force enable >/dev/null; echo "открыты 22, 10443, 5222"
fi

say "7/7 Сборка и запуск (первый раз 10–20 минут)"
docker compose up -d --build

IP=$(curl -fsS https://api.ipify.org || hostname -I | awk '{print $1}')
say "Готово!"
echo "Сервер:   $IP:10443  ($DUCKDNS_DOMAIN.duckdns.org)"
echo "Статус:   cd $DIR && docker compose ps"
echo "Логи:     docker compose logs -f teamgram bot"
echo "Пришли в чат IP-адрес $IP — он нужен для сборки приложений."
