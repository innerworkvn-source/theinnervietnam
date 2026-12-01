#!/usr/bin/env bash
# Chuẩn bị "trợ lý Telegram" trên VPS (chạy bằng root, SAU KHI app đã chạy bằng deploy/setup.sh):
#   bash deploy/assistant/setup-assistant.sh
# Script chỉ chuẩn bị môi trường. Các bước cần bạn tự làm (đăng nhập Claude, token bot, ghép Telegram) in ở cuối.
set -euo pipefail
APP=/opt/inner-agency
SRC=/home/dev/app
[ "$(id -u)" = 0 ] || { echo "Chạy bằng root"; exit 1; }
[ -d "$APP/.git" ] || { echo "Chưa có $APP — chạy deploy/setup.sh trước."; exit 1; }

apt-get update && apt-get install -y curl unzip tmux git
id -u dev >/dev/null 2>&1 || adduser --disabled-password --gecos "" dev

# --- Lệnh deploy: dev chỉ được chạy đúng lệnh này bằng quyền root, không làm gì khác ---
cat > /usr/local/bin/deploy-inner <<'EOS'
#!/usr/bin/env bash
# Đưa code đã commit trong /home/dev/app lên bản chạy thật. Sao lưu trước, kiểm tra sau, lỗi thì tự quay lại.
set -euo pipefail
APP=/opt/inner-agency; SRC=/home/dev/app; DATA=/var/lib/inner-agency
cd "$APP"
OLD=$(git rev-parse HEAD)
echo "Sao lưu dữ liệu..."
runuser -u agency -- env DB_PATH=$DATA/data.db UPLOAD_DIR=$DATA/uploads python3 "$APP/server.py" --backup "$DATA/backups" >/dev/null
echo "Lấy code mới..."
git -c safe.directory='*' pull --ff-only "$SRC" main
[ -f deploy/coming-soon.html ] && [ -d /var/www/coming-soon ] && cp deploy/coming-soon.html /var/www/coming-soon/index.html
systemctl restart inner-agency
sleep 3
code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/api/me || true)
if [ "$code" != 200 ] && [ "$code" != 401 ]; then
  echo "LỖI: app không phản hồi (mã $code). Quay lại bản cũ $OLD"
  git reset --hard "$OLD"
  systemctl restart inner-agency
  exit 1
fi
echo "Deploy xong: $(git log --oneline -1)"
EOS
chmod 755 /usr/local/bin/deploy-inner
echo "dev ALL=(root) NOPASSWD: /usr/local/bin/deploy-inner" > /etc/sudoers.d/dev-deploy
chmod 440 /etc/sudoers.d/dev-deploy
visudo -cf /etc/sudoers.d/dev-deploy

# --- Khoá SSH để dev đẩy code lên GitHub (chỉ cấp quyền cho đúng repo này) ---
sudo -u dev bash -c '
  mkdir -p ~/.ssh && chmod 700 ~/.ssh
  [ -f ~/.ssh/id_ed25519 ] || ssh-keygen -t ed25519 -N "" -C "vps-dev" -f ~/.ssh/id_ed25519 -q
  ssh-keyscan -t ed25519 github.com >> ~/.ssh/known_hosts 2>/dev/null
  [ -d '"$SRC"'/.git ] || git -c safe.directory="*" clone '"$APP"' '"$SRC"'
  cd '"$SRC"'
  git remote set-url origin git@github.com:innerworkvn-source/theinnervietnam.git
  git config user.name "Inner Agency"
  git config user.email "inner-agency@users.noreply.github.com"
  git branch -M main
'

# --- Quy tắc và quyền cho Claude của user dev ---
sudo -u dev mkdir -p /home/dev/.claude
cat > /home/dev/.claude/CLAUDE.md <<'EOS'
# Quy tắc làm việc (trợ lý trên VPS, nhận lệnh qua Telegram)
- Trả lời tiếng Việt, ngắn gọn, nói rõ đã làm gì và chưa làm gì. Không gửi token, mật khẩu hay nội dung file cấu hình qua Telegram.
- Chỉ làm việc trong /home/dev/app. Không đọc hay sửa /etc, /var/lib/inner-agency, /opt (trừ qua lệnh deploy).
- Quy trình sửa code: sửa -> chạy `python3 tests/test_api.py` -> báo kết quả -> commit trong /home/dev/app. Test lỗi thì không commit.
- Triển khai lên domain bằng `sudo deploy-inner`. CHỈ chạy khi người dùng vừa nhắn rõ chữ "deploy" (hoặc "triển khai") trong tin nhắn mới nhất. Trước đó phải tóm tắt thay đổi và chờ xác nhận.
- Sau khi deploy xong: `git push origin main` để lưu lên GitHub, rồi báo kết quả.
- Không xoá dữ liệu, không đổi quyền, không cài thêm phần mềm hệ thống nếu người dùng chưa yêu cầu rõ.
EOS
cat > /home/dev/.claude/settings.json <<'EOS'
{
  "permissions": {
    "allow": [
      "Read(/home/dev/app/**)", "Edit(/home/dev/app/**)", "Write(/home/dev/app/**)",
      "Bash(git status:*)", "Bash(git diff:*)", "Bash(git log:*)", "Bash(git add:*)", "Bash(git commit:*)",
      "Bash(python3 tests/test_api.py:*)"
    ],
    "deny": [
      "Read(/etc/**)", "Read(/var/lib/inner-agency/**)", "Read(/root/**)", "Read(/home/dev/.ssh/**)"
    ]
  }
}
EOS
chown -R dev:dev /home/dev/.claude

# --- Cài Bun và Claude Code cho dev ---
sudo -u dev bash -lc 'command -v bun >/dev/null || curl -fsSL https://bun.sh/install | bash'
sudo -u dev bash -lc 'command -v claude >/dev/null || curl -fsSL https://claude.ai/install.sh | bash'

# --- Dịch vụ giữ Claude chạy nền trong tmux (chưa bật; bạn bật sau khi đăng nhập và ghép Telegram) ---
cat > /etc/systemd/system/claude-assistant.service <<'EOS'
[Unit]
Description=Claude assistant (Telegram channel)
After=network-online.target
[Service]
Type=forking
User=dev
WorkingDirectory=/home/dev/app
Environment=PATH=/home/dev/.local/bin:/home/dev/.bun/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=/usr/bin/tmux new-session -d -s claude -c /home/dev/app 'claude --channels plugin:telegram@claude-plugins-official'
ExecStop=/usr/bin/tmux kill-session -t claude
Restart=on-failure
RestartSec=10
[Install]
WantedBy=multi-user.target
EOS
systemctl daemon-reload

echo
echo "=== XONG PHẦN CHUẨN BỊ ==="
echo "1) Thêm khoá này vào GitHub: repo > Settings > Deploy keys > Add deploy key, tick 'Allow write access':"
cat /home/dev/.ssh/id_ed25519.pub
echo "2) Làm tiếp các bước đăng nhập Claude, cài plugin, ghép Telegram theo hướng dẫn."
