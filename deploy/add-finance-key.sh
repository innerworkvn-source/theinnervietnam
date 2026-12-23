#!/usr/bin/env bash
# Cài khoá CHỈ-THÊM thu/chi. Chạy một lần bằng root:  sudo bash /opt/inner-agency/deploy/add-finance-key.sh
# Muốn tắt: xoá dòng FINANCE_ADD_KEY trong /etc/inner-agency.env rồi systemctl restart inner-agency
set -euo pipefail
ENV=/etc/inner-agency.env
KEY=$(sed -n 's/^FINANCE_ADD_KEY=//p' "$ENV" | head -1)
if [ -z "$KEY" ]; then
  KEY=$(head -c 32 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 40)
  printf '\nFINANCE_ADD_KEY=%s\n' "$KEY" >> "$ENV"
fi
# ghi bằng chính user dev, không ghi bằng root vào thư mục của dev
printf '%s\n' "$KEY" | runuser -u dev -- sh -c 'umask 077; cat > /home/dev/app/.finance-key'
systemctl restart inner-agency
echo "Xong: đã bật khoá thêm thu chi."
