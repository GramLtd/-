#!/usr/bin/env bash
# LarpGram one-shot installer for Ubuntu 22.04 (run as root, safe to re-run).
#
#   git clone -b claude/gallant-hawking-o0j2mu https://github.com/gramltd/- /opt/larpgram
#   bash /opt/larpgram/server/install.sh
#
# Asks (hidden input) for the auth bot token and the DuckDNS token, generates every other
# secret locally. Nothing secret is ever written to the git checkout's tracked files.
set -euo pipefail

LARPGRAM_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MT_TAG="v0.45.232.1030"
MT_REPO="${MT_REPO:-https://github.com/loyldg/mytelegram}"
MT_VERSION="0.45.232.1030"
MT_DIR="$LARPGRAM_DIR/mytelegram"
COMPOSE_DIR="$MT_DIR/docker/compose"
SECRETS="$LARPGRAM_DIR/.secrets"
DOMAIN_DEFAULT="larpgram.duckdns.org"

say()  { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
die()  { printf '\033[1;31m%s\033[0m\n' "$*" >&2; exit 1; }
rand() { openssl rand -hex "${1:-24}"; }

[ "$(id -u)" = 0 ] || die "Run as root: sudo bash $0"
cd "$LARPGRAM_DIR"

# ---------------------------------------------------------------- system
if [ -z "${LARPGRAM_SKIP_SYSTEM:-}" ]; then
say "System packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq git curl openssl ca-certificates python3-venv python3-pip cron >/dev/null

if ! swapon --show | grep -q .; then
  say "Creating 4G swap (building the server needs it on a 4GB VPS)"
  fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

if ! command -v docker >/dev/null; then
  say "Installing Docker"
  curl -fsSL https://get.docker.com | sh >/dev/null
fi
systemctl enable --now docker >/dev/null
fi

# ---------------------------------------------------------------- secrets
if [ ! -f "$SECRETS" ]; then
  say "Settings"
  read -rp "Domain [$DOMAIN_DEFAULT]: " DOMAIN; DOMAIN="${DOMAIN:-$DOMAIN_DEFAULT}"
  read -rsp "Auth bot token from @BotFather (input hidden): " BOT_TOKEN; echo
  [[ "$BOT_TOKEN" =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]] || die "That does not look like a bot token"
  read -rsp "DuckDNS token (input hidden, empty to skip): " DUCKDNS_TOKEN; echo
  umask 077
  cat > "$SECRETS" <<EOF
DOMAIN=$DOMAIN
BOT_TOKEN=$BOT_TOKEN
DUCKDNS_TOKEN=$DUCKDNS_TOKEN
API_SECRET=$(rand 32)
BOTDB_PASSWORD=$(rand 24)
RABBIT_PASSWORD=$(rand 24)
MINIO_ACCESS=larp$(rand 6)
MINIO_SECRET=$(rand 24)
ACCESS_HASH_KEY=$(rand 32)
MESSAGE_KEY=$(openssl rand -base64 32)
INDEX_KEY=$(openssl rand -base64 32)
EOF
  umask 022
fi
# shellcheck disable=SC1090
source "$SECRETS"

# ---------------------------------------------------------------- DuckDNS
PUBLIC_IP="${PUBLIC_IP:-}"
[ -n "$PUBLIC_IP" ] || PUBLIC_IP="$(curl -4fsS https://api.ipify.org || curl -4fsS https://ifconfig.me)"
[ -n "$PUBLIC_IP" ] || die "Could not detect the public IP"
if [ -n "${DUCKDNS_TOKEN:-}" ]; then
  say "DuckDNS: $DOMAIN -> $PUBLIC_IP"
  SUB="${DOMAIN%%.duckdns.org}"
  install -m 700 /dev/null /usr/local/bin/larpgram-duckdns
  cat > /usr/local/bin/larpgram-duckdns <<EOF
#!/bin/sh
curl -fsS "https://www.duckdns.org/update?domains=$SUB&token=$DUCKDNS_TOKEN&ip=" -o /dev/null
EOF
  /usr/local/bin/larpgram-duckdns || echo "DuckDNS update failed (check the token), continuing"
  echo "*/5 * * * * root /usr/local/bin/larpgram-duckdns" > /etc/cron.d/larpgram-duckdns
fi

# ---------------------------------------------------------------- server key
if [ ! -f keys/server_private.pkcs8.key ]; then
  say "Generating the server RSA key (private, never leaves this VPS)"
  mkdir -p keys && chmod 700 keys
  openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out keys/server_private.pkcs8.key 2>/dev/null
  openssl rsa -in keys/server_private.pkcs8.key -RSAPublicKey_out -out keys/server_public.pem 2>/dev/null
  chmod 644 keys/server_private.pkcs8.key   # read by the auth-server container user
fi

# ---------------------------------------------------------------- MyTelegram source + patch
if [ ! -d "$MT_DIR/.git" ]; then
  say "Downloading MyTelegram $MT_TAG"
  git clone -q --depth 1 -b "$MT_TAG" "$MT_REPO" "$MT_DIR"
fi
if ! git -C "$MT_DIR" diff --quiet || [ -n "$(git -C "$MT_DIR" ls-files --others --exclude-standard source)" ]; then
  say "Re-applying the LarpGram patch"
  git -C "$MT_DIR" checkout -q -- . && git -C "$MT_DIR" clean -qfd source
fi
git -C "$MT_DIR" apply --whitespace=nowarn "$LARPGRAM_DIR/server/patches/larpgram-mytelegram.patch"

# ---------------------------------------------------------------- configuration
say "Writing configuration"
ENVF="$COMPOSE_DIR/.env"
git -C "$MT_DIR" show HEAD:docker/compose/.env > "$ENVF"
setenv() { # setenv KEY VALUE  (replace, uncomment or append)
  local k="$1" v="$2"
  if grep -qE "^#? ?$k=" "$ENVF"; then
    sed -i -E "s|^#? ?$k=.*|$k=${v//|/\\|}|" "$ENVF"
  else
    echo "$k=$v" >> "$ENVF"
  fi
}
setenv MyTelegramVersion "$MT_VERSION"
setenv RabbitMQ__Connections__Default__UserName larpgram
setenv RabbitMQ__Connections__Default__Password "$RABBIT_PASSWORD"
setenv RabbitMQ__ErlangCookie "$(rand 16)"
setenv Minio__AccessKey "$MINIO_ACCESS"
setenv Minio__SecretKey "$MINIO_SECRET"
setenv App__AccessHashSecretKey "$ACCESS_HASH_KEY"
setenv App__EncryptionConfig__MessageKeys__0__Key "$MESSAGE_KEY"
setenv App__EncryptionConfig__IndexKeys__0__Key "$INDEX_KEY"
setenv App__CreateTestUsers False
setenv App__FixedVerifyCode ""
setenv App__CheckPhoneNumberFormat False
for i in 0 1 2 3; do setenv "App__DcOptions__${i}__IpAddress" "$PUBLIC_IP"; done
setenv LARPGRAM_DIR "$LARPGRAM_DIR"
setenv LARPGRAM_API_SECRET "$API_SECRET"
setenv LARPGRAM_BOTDB_PASSWORD "$BOTDB_PASSWORD"
chmod 600 "$ENVF"

umask 077
cat > "$LARPGRAM_DIR/bot/.env" <<EOF
BOT_TOKEN=$BOT_TOKEN
ADMIN_IDS=[5621979673]
TON_WALLET=UQDB2kkG2V_RGV8SClMrJu9bY8EiB-P386hY8w8as_dmFZZU
EOF
umask 022

# ---------------------------------------------------------------- start
COMPOSE=(docker compose --project-directory "$COMPOSE_DIR" -p larpgram
         -f "$COMPOSE_DIR/docker-compose.yml" -f "$LARPGRAM_DIR/server/docker-compose.larpgram.yml"
         ${LARPGRAM_EXTRA_COMPOSE:+-f "$LARPGRAM_EXTRA_COMPOSE"})
cat > "${LARPGRAM_BIN:-/usr/local/bin}/larpgram" <<EOF
#!/bin/sh
# Shortcut: larpgram ps | larpgram logs -f bot | larpgram restart ...
# larpgram errors [hours] : which requests failed for the users, most frequent first
if [ "\$1" = errors ]; then
  ${COMPOSE[*]} logs --no-color --since "\${2:-24}h" messenger-query-server messenger-command-server 2>&1 |
    grep -oE 'method not implemented, handler: "?[A-Za-z]+|Process request failed, handler: "?[A-Za-z]+|LarpGram gift error [A-Z_]+' |
    sed -E 's/Process request failed, handler: "?/failed: /; s/method not implemented, handler: "?/missing: /' |
    sort | uniq -c | sort -rn | head -40
  exit 0
fi
exec ${COMPOSE[*]} "\$@"
EOF
chmod 755 "${LARPGRAM_BIN:-/usr/local/bin}/larpgram"

say "Building the patched LarpGram server (10-20 minutes the first time)"
if [ -z "${LARPGRAM_NO_BUILD:-}" ]; then
  "${COMPOSE[@]}" pull -q --ignore-buildable 2>/dev/null || "${COMPOSE[@]}" pull -q --ignore-pull-failures || true
  "${COMPOSE[@]}" build
fi
say "Starting"
# MyTelegram containers run as the non-root "app" user (uid 1654): give it its data folders
for d in data-seeder gateway auth session file/uploads command-server query-server sms-sender; do
  mkdir -p "$COMPOSE_DIR/data/mytelegram/$d"
done
chown -R 1654:1654 "$COMPOSE_DIR/data/mytelegram"
"${COMPOSE[@]}" up -d --no-build

say "Waiting for the auth bot API"
for _ in $(seq 1 90); do
  curl -fsS http://127.0.0.1:8088/health >/dev/null 2>&1 && break; sleep 2
done
curl -fsS http://127.0.0.1:8088/health >/dev/null || die "Bot API did not start: larpgram logs bot"

# ---------------------------------------------------------------- gifts
say "Generating and uploading LarpGram gifts"
VENV="$LARPGRAM_DIR/.venv"
[ -x "$VENV/bin/python" ] || python3 -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade pip
"$VENV/bin/pip" install -q "lottie==0.7.2" "telethon==1.46.0" "aiohttp>=3.9"
"$VENV/bin/python" server/gifts/make_stickers.py "$LARPGRAM_DIR/.gifts-build"
SEEDED=
for attempt in 1 2 3 4 5 6; do
  if "$VENV/bin/python" server/gifts/seed_gifts.py --server 127.0.0.1:20443 --bot http://127.0.0.1:8088 \
       --secret "$API_SECRET" --pubkey keys/server_public.pem --stickers "$LARPGRAM_DIR/.gifts-build"; then
    SEEDED=1; break
  fi
  echo "server not ready yet, retry $attempt/6 in 20s"; sleep 20
done

[ -n "$SEEDED" ] || die "Gift upload failed. The server runs, re-run this script later to retry: bash $0"

# ---------------------------------------------------------------- firewall
if command -v ufw >/dev/null && ufw status 2>/dev/null | grep -q "Status: active"; then
  for port in 20443 20543 20643 20644 30443 30444; do ufw allow "$port/tcp" >/dev/null; done
  say "ufw: opened the MTProto/WebSocket ports"
fi

# ---------------------------------------------------------------- done
say "LarpGram is running"
cat <<EOF
  Server address : $PUBLIC_IP  (domain $DOMAIN), MTProto port 20443
  Auth bot       : open your bot in Telegram and press /start
  Manage         : larpgram ps | larpgram logs -f bot | larpgram restart
  Server public key (goes into the Android/iOS client builds):

$(cat keys/server_public.pem)

  Apps: put this key into clients/server_public.pem on GitHub (branch claude/gallant-hawking-o0j2mu),
  the Android APK and iOS IPA are then built automatically (GitHub -> Releases).

  Keep $SECRETS and $LARPGRAM_DIR/keys private (backups only).
EOF
