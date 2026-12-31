# Website giới thiệu The Inner Vietnam

Trang tĩnh, song ngữ VI (gốc) / EN. Mỗi trang là một file HTML dựng sẵn chữ để Google đọc được.

## Cấu trúc
- `src/content.js` — toàn bộ chữ (VI/EN), tiêu đề + mô tả SEO từng trang, đường dẫn (slug), email/điện thoại/mạng xã hội.
- `src/build.js` — dựng ra thư mục `dist/` (26 trang, `sitemap.xml`, `robots.txt`, `404.html`, dữ liệu cấu trúc JSON-LD, hreflang, canonical, Open Graph).
- `css/styles.css`, `js/site.js` (hiệu ứng, lọc dự án, form), `assets/` (ảnh, font, video, logo).

## Chạy thử trên máy
```
cd website && node src/build.js && python3 -m http.server 8920 -d dist
```
Mở http://127.0.0.1:8920/

## Đường dẫn
Tiếng Việt ở gốc: `/`, `/dich-vu/`, `/dich-vu/<tên-dịch-vụ>/`, `/du-an/`, `/lien-he/`.  Tiếng Anh: `/en/`, `/en/services/…`, `/en/showcase/`, `/en/contact/`.

## Đưa lên VPS (cách đang dùng)
1. DNS ở iNET: bản ghi `A` cho `theinnervn.com` và `www` trỏ về `222.255.180.109`. Không đụng bản ghi `noibo`.
2. Trên VPS (root), một lần đầu: `cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.bak && cat /home/dev/app/website/Caddyfile.snippet >> /etc/caddy/Caddyfile && caddy validate --config /etc/caddy/Caddyfile && systemctl reload caddy`
3. Mỗi lần cập nhật (sau khi push lên GitHub): `bash /home/dev/app/website/deploy-vps.sh`
4. App nội bộ cần chạy với `TRUST_PROXY=1` để giới hạn form theo từng người gửi (nếu không, mọi người dùng chung một giới hạn).

(Có thể dùng Vercel/Cloudflare Pages thay thế: `vercel.json` đã sẵn.)

## Sau khi đăng
1. Google Search Console: thêm `theinnervn.com` (xác minh bằng bản ghi DNS TXT), gửi `https://theinnervn.com/sitemap.xml`.
2. Điền link thật Instagram/Facebook/LinkedIn trong `src/content.js` (mục `SITE.socials`) — hiện còn `#`.
3. Tạo Google Business Profile cho studio Đà Nẵng.

## Form liên hệ
Gửi về app nội bộ qua `SITE.contactEndpoint` (`/api/public/contact`). App chỉ nhận từ các trang trong biến môi trường `SITE_ORIGINS`.
