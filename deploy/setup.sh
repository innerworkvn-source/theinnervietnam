#!/usr/bin/env bash
# Cài / cập nhật Inner Agency lên Ubuntu (chạy bằng root):
#   bash setup.sh noibo.tenmien.vn [tenmien.vn]
# Tham số 2 (tuỳ chọn): tên miền gốc — hiển thị trang "Coming soon" (deploy/coming-soon.html), www chuyển về tên gốc.
# Cần: tên miền đã trỏ (bản ghi A) về IP máy chủ, và mã nguồn đã nằm ở /opt/inner-agency.
set -euo pipefail
DOMAIN="${1:?Cách dùng: bash setup.sh noibo.tenmien.vn [tenmien.vn]}"
ROOT_DOMAIN="${2:-}"
APP=/opt/inner-agency
DATA=/var/lib/inner-agency
[ -f "$APP/server.py" ] || { echo "Chưa thấy $APP/server.py — hãy đưa mã nguồn vào $APP trước."; exit 1; }

apt-get update
apt-get install -y python3 ufw debian-keyring debian-archive-keyring apt-transport-https curl gpg
if ! command -v caddy >/dev/null; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update && apt-get install -y caddy
fi

id -u agency >/dev/null 2>&1 || useradd --system --home "$DATA" --shell /usr/sbin/nologin agency
mkdir -p "$DATA/uploads" "$DATA/backups"
chown -R agency:agency "$DATA"

# Cấu hình bí mật (token Telegram, mã công ty). Sửa file này rồi: systemctl restart inner-agency
if [ ! -f /etc/inner-agency.env ]; then
  cat > /etc/inner-agency.env <<ENV
HOST=127.0.0.1
PORT=8000
COOKIE_SECURE=1
TRUST_PROXY=1
DB_PATH=$DATA/data.db
UPLOAD_DIR=$DATA/uploads
TEAM_CODE=$(head -c 12 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 10)
TELEGRAM_BOT_TOKEN=
ENV
  chmod 600 /etc/inner-agency.env
fi

cat > /etc/systemd/system/inner-agency.service <<UNIT
[Unit]
Description=Inner Agency
After=network.target
[Service]
User=agency
WorkingDirectory=$APP
EnvironmentFile=/etc/inner-agency.env
ExecStart=/usr/bin/python3 $APP/server.py
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
UNIT

cat > /etc/caddy/Caddyfile <<CADDY
$DOMAIN {
	encode gzip
	reverse_proxy 127.0.0.1:8000
}
CADDY
if [ -n "$ROOT_DOMAIN" ]; then
  mkdir -p /var/www/coming-soon
  cp "$APP/deploy/coming-soon.html" /var/www/coming-soon/index.html
  cat >> /etc/caddy/Caddyfile <<CADDY

$ROOT_DOMAIN {
	encode gzip
	root * /var/www/coming-soon
	file_server
}
www.$ROOT_DOMAIN {
	redir https://$ROOT_DOMAIN{uri} permanent
}
CADDY
fi

# Sao lưu mỗi đêm 02:00, giữ 14 bản gần nhất
cat > /etc/cron.d/inner-agency-backup <<CRON
0 2 * * * agency env DB_PATH=$DATA/data.db UPLOAD_DIR=$DATA/uploads /usr/bin/python3 $APP/server.py --backup $DATA/backups
CRON

ufw allow OpenSSH && ufw allow 80,443/tcp && ufw --force enable
systemctl daemon-reload
systemctl enable --now inner-agency
systemctl restart caddy
sleep 2
echo; echo "Xong. Mở https://$DOMAIN"
echo "Mã công ty để đăng ký: $(grep ^TEAM_CODE= /etc/inner-agency.env | cut -d= -f2)"
echo "Người đăng ký đầu tiên là Giám đốc — hãy tự đăng ký ngay."
echo "Điền token Telegram: nano /etc/inner-agency.env  rồi  systemctl restart inner-agency"
