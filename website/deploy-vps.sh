#!/bin/bash
# Đưa website lên VPS: kéo mã mới, dựng trang, chép vào thư mục Caddy phục vụ.
# Chạy bằng root trên VPS:  bash /home/dev/app/website/deploy-vps.sh
set -euo pipefail
APP=/home/dev/app
WEB=/var/www/theinner

su - dev -c "cd $APP && git pull --ff-only origin main"

if ! command -v node >/dev/null 2>&1; then
  echo "Chưa có Node.js, đang cài..."
  apt-get update -qq && apt-get install -y -qq nodejs
fi

su - dev -c "cd $APP/website && node src/build.js"

# chép sang thư mục mới rồi đổi tên một lần để không có lúc trang bị thiếu file
rm -rf "$WEB.new"
mkdir -p "$(dirname "$WEB")"
cp -r "$APP/website/dist" "$WEB.new"
chmod -R a+rX "$WEB.new"
rm -rf "$WEB.old"
[ -d "$WEB" ] && mv "$WEB" "$WEB.old"
mv "$WEB.new" "$WEB"
rm -rf "$WEB.old"
echo "Xong. Trang đã cập nhật tại $WEB ($(find "$WEB" -name index.html | wc -l) trang)."
