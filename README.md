# Inner Agency — quản lý dự án cho agency (nội bộ)

Một file `server.py` (Python 3, chỉ thư viện chuẩn) + một file `index.html`. Không cần cài thêm gì.

## Chạy

```bash
python3 server.py
```

Mở http://localhost:8000. Server in ra **mã công ty**. Người đăng ký đầu tiên là **Giám đốc (Admin)**; những người sau đăng ký bằng mã công ty (vai trò Nhân viên), admin đổi vai trò ở mục Nhân sự.

Cho cả công ty dùng trong mạng nội bộ: `HOST=0.0.0.0 python3 server.py`, rồi mọi người mở `http://<IP máy chủ>:8000`.

## Không mở được? Kiểm tra theo thứ tự

1. **Đã chạy server chưa?** Phải có một cửa sổ Terminal đang chạy `python3 server.py` và giữ mở. Đóng cửa sổ đó là server dừng.
2. **Đừng bấm đúp `index.html`.** Phải mở bằng địa chỉ `http://localhost:8000` trong trình duyệt.
3. **Windows:** dùng `python server.py` hoặc `py server.py` (không có `python3`). Cần cài Python 3 từ python.org và tick "Add Python to PATH".
4. **macOS:** nếu hiện hộp thoại "cài công cụ dòng lệnh", bấm Cài đặt, đợi xong rồi chạy lại.
5. **Báo "Không mở được cổng 8000":** có chương trình khác đang dùng cổng. Chạy `PORT=8001 python3 server.py` rồi mở `http://localhost:8001` (Windows PowerShell: `$env:PORT=8001; python server.py`).
6. **Không có mã công ty để đăng ký:** mã nằm ở dòng "MÃ CÔNG TY" trong Terminal đang chạy server. Hoặc tự đặt: `TEAM_CODE=abc123 python3 server.py`.
7. **Mở từ máy khác trong mạng:** chạy `HOST=0.0.0.0 python3 server.py` rồi mở `http://<IP máy chủ>:8000`; tường lửa phải cho phép cổng đó.

## Cấu hình (biến môi trường)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `PORT` | 8000 | Cổng |
| `HOST` | 127.0.0.1 | `0.0.0.0` để mở cho mạng nội bộ |
| `TEAM_CODE` | tự sinh | Mã mời đăng ký |
| `MAX_USERS` | 12 | Số tài khoản tối đa |
| `MAX_FILE_MB` | 20 | Dung lượng tối đa mỗi file đính kèm |
| `DB_PATH` / `UPLOAD_DIR` | `data.db` / `uploads/` | Nơi lưu dữ liệu |
| `TELEGRAM_BOT_TOKEN` | (trống) | Bật nhắc sáng/tối cho Giám đốc qua Telegram |
| `MORNING_AT` / `EVENING_AT` | 08:00 / 18:00 | Giờ nhắc (giờ Việt Nam, đổi được trong app) |
| `TZ_HOURS` | 7 | Múi giờ so với UTC |
| `COOKIE_SECURE` | (trống) | Đặt `1` khi chạy sau HTTPS |
| `TRUST_PROXY` | (trống) | Đặt `1` khi đứng sau reverse proxy (dùng `X-Forwarded-For` để giới hạn đăng nhập sai) |

## Telegram (nhắc lịch cho Giám đốc)

1. Trên Telegram nhắn **@BotFather** → `/newbot` → lấy token.
2. Chạy: `TELEGRAM_BOT_TOKEN='123456:AAF...' python3 server.py` (token là chuỗi thật, **không** có dấu `<` `>`).
3. Đăng nhập bằng tài khoản Giám đốc → mục **Hôm nay** → **Liên kết Telegram** → làm theo hướng dẫn.

Server phải chạy liên tục thì mới nhắc đúng giờ. Đừng để lộ token; nếu lộ, đổi bằng `/revoke` ở @BotFather.

## Sao lưu và khôi phục

Sao lưu (an toàn khi server đang chạy; gồm database và file đính kèm, giữ 14 bản gần nhất):

```bash
python3 server.py --backup backups
```

Nên chạy mỗi ngày bằng cron, ví dụ 23:00:

```
0 23 * * * cd /duong/dan/den/app && python3 server.py --backup backups
```

Khôi phục: dừng server → giải nén file `.zip` gần nhất → chép `data.db` đè lên `data.db`, chép thư mục `uploads/` vào chỗ cũ → chạy lại server. Hãy thử khôi phục thử một lần trước khi cần đến.

## Đưa ra ngoài Internet

App chưa tự có HTTPS. Nếu truy cập từ ngoài văn phòng, đặt sau một reverse proxy có HTTPS (Caddy, nginx…), chạy với `COOKIE_SECURE=1 TRUST_PROXY=1`, và chỉ mở cổng của proxy.

## Phân quyền

| | Giám đốc (Admin) | POD (PM hoặc Account) | Nhân viên |
|---|---|---|---|
| Khách hàng, dự án | tạo/sửa/xoá | tạo/sửa | chỉ thấy tên khách đã chốt |
| Task | tất cả | tạo/sửa/xoá, duyệt task của dự án mình phụ trách | đề xuất task (chờ duyệt), cập nhật task được giao, không xoá |
| Giờ làm | của mọi người | xem của mọi người | ghi và xem của mình |
| Tài chính, nhân sự, lịch sử thay đổi | có | không | không |
| Lịch cá nhân, nhắc Telegram | chỉ Giám đốc | không | không |

## Giới hạn đã biết

- Kéo-thả Kanban dùng kéo-thả của trình duyệt nên **không dùng được bằng cảm ứng trên điện thoại**; trên điện thoại mở task rồi đổi trạng thái trong hộp thoại.
- Chưa có thuế, công nợ, hoá đơn; chưa có "quên mật khẩu" qua email (admin đặt lại mật khẩu ở mục Nhân sự). Nếu admin duy nhất quên mật khẩu thì phải sửa database trực tiếp.
- SQLite một file, một máy chủ: phù hợp công ty 7–10 người.
- Giới hạn đăng nhập sai lưu trong bộ nhớ, mất khi khởi động lại server.
