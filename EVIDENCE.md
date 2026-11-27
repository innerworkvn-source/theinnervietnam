# Bằng chứng kiểm tra (chạy ngày 27/11/2026)

Mọi con số dưới đây lấy từ lần chạy trong phiên làm việc này, không phải ghi nhớ từ trước.

## 1. Đã chạy test nào?

| Test | Kết quả | Cách chạy lại |
|---|---|---|
| `tests/test_api.py`: 66 kiểm tra có assert (phân quyền, task nghẽn/duyệt, pipeline khách, CSV, tài chính tự động, bình luận/file, lịch Giám đốc, bảo mật, sao lưu) | **66/66 đạt**, mã thoát 0 | `python3 tests/test_api.py` |
| `tests/test_db_lock.py`: Telegram chậm 4 giây không được chặn thao tác ghi | **đạt** (ghi mất 0,00 giây; trước khi sửa mất 3,1 giây) | `python3 tests/test_db_lock.py` |
| Fuzz API: 8.607 request sai định dạng (kiểu dữ liệu sai, số cực lớn, JSON hỏng, id quá lớn…) | **0 lỗi 500** (lần đầu có 1, đã sửa) | chạy bằng script tạm, không lưu trong dự án |
| Bộ test Telegram giả lập + bộ nhắc sáng/tối (26 kiểm tra: liên kết mã một lần, không gửi trùng, thử lại khi lỗi, bỏ qua khi khởi động muộn, token không lộ) | đạt khi chạy ở các đợt trước | script tạm, **không lưu trong dự án** |

Lưu ý trung thực: `test_api.py` lúc đầu **66 kiểm tra có 2 lỗi**. Cả hai là giả định sai của bài test (nhân viên đã đổi trạng thái task nên không còn nghẽn; dự án đã bị xoá nên file cũng bị xoá), không phải lỗi sản phẩm. Đã sửa bài test và chạy lại.

## 2. Những flow đã click thử thật

Bằng chuột và bàn phím thật trong trình duyệt, từ cơ sở dữ liệu trống:

1. Đăng nhập sai mật khẩu → báo "Sai email hoặc mật khẩu" (ảnh 01).
2. Đăng ký sai mã công ty → báo "Mã công ty không đúng" (ảnh 02); sửa mã → đăng ký thành công, vào trang Tổng quan (ảnh 03).
3. Thêm khách hàng: chọn giai đoạn "Đang chốt" → hiện ô lý do bắt buộc (ảnh 05); bấm Lưu khi chưa ghi lý do → **bị chặn, không lưu**; ghi lý do → lưu được.
4. Tạo dự án có giá trị hợp đồng → **khoản thu 100% tự sinh** ở trang chi tiết dự án (ảnh 06).
5. Tạo task từ trang dự án → xuất hiện ở cột "Cần làm" (ảnh 07).
6. **Kéo-thả thẻ bằng chuột thật** từ "Cần làm" sang "Đang làm" → thẻ chuyển cột (ảnh 08). Lần thử đầu tôi kéo sai vị trí nên không chuyển; lần sau đúng.
7. Hết phiên đăng nhập → bấm menu → về trang đăng nhập kèm thông báo (ảnh 11); đăng nhập lại bằng bàn phím.

Các flow khác (duyệt task của nhân viên, bình luận, tải file, chia đợt thanh toán, chốt dự án, lịch Giám đốc, đổi mật khẩu, xung đột khi hai người sửa) được kiểm bằng cách **gọi API và kích hoạt sự kiện bằng JavaScript** trong trình duyệt ở các đợt trước, không phải bằng chuột thật. Phần API đã có assert trong `tests/test_api.py`.

## 3. Desktop và mobile

- **Desktop** (khung trình duyệt ~800–1024 px): đã xem cả 11 màn hình ở các đợt trước và các màn hình ở mục 2.
- **Mobile** (giả lập 375 × 812): đo cả 11 trang, **không trang nào tràn ngang**; ảnh 12–14. Phát hiện thẻ số mỗi thẻ một hàng nên phải cuộn nhiều, đã chuyển thành 2 cột (ảnh 15 là bản trước khi sửa).
- **Chưa kiểm**: điện thoại thật, Safari/Firefox, chế độ tối bằng mắt (có hỗ trợ trong CSS nhưng không chụp lại).

## 4. Loading, empty, error

| Trạng thái | Có? | Bằng chứng |
|---|---|---|
| Loading | Có (mới thêm hôm nay): vòng xoay "Đang tải…" khi đổi trang; "Đang tải…" trong tab bình luận/file | ảnh 09 (giả lập mạng chậm 4 giây) |
| Empty | Có: Tổng quan, Khách hàng ("Bắt đầu danh sách khách hàng"), bảng task ("Trống"), tab file/bình luận, tài chính | ảnh 03, 04 |
| Error | Có: lỗi mạng ("Không kết nối được máy chủ"), hết phiên, sai mật khẩu/mã, lỗi từng ô trong form, xung đột 409, trang lỗi có nút **Thử lại** | ảnh 01, 02, 10, 11 |

Trước hôm nay **chưa có** loading cho từng trang (màn hình trắng trong lúc tải); đã sửa.

## 5. Ảnh chụp hoặc link xem thử

- 15 ảnh chụp nằm ở thư mục `evidence/` của dự án (tên có số thứ tự như trên).
- **Không có link xem thử công khai**: app cần server Python chạy, nên chỉ chạy được trên máy. Xem thử: `python3 server.py` rồi mở http://localhost:8000.

## 6. File đã thay đổi / tạo

| File | Dòng | Ghi chú |
|---|---|---|
| `server.py` | 1556 | API, quyền, SQLite, Telegram, bộ lập lịch, sao lưu |
| `index.html` | 1006 | Toàn bộ giao diện. Hôm nay sửa: loading, thứ tự đóng hộp thoại, nút Thử lại, nút "Tải thêm" lúc lỗi, lưới 2 cột trên mobile |
| `README.md` | 74 | Cách chạy, cấu hình, Telegram, sao lưu/khôi phục |
| `plan.md` | 238 | Plan và kết quả 5 đợt |
| `tests/test_api.py` | 193 | **Mới hôm nay**: 66 kiểm tra có assert |
| `tests/test_db_lock.py` | 49 | **Mới hôm nay**: hồi quy lỗi treo khoá DB |
| `evidence/` | 15 ảnh | **Mới hôm nay** |
| `EVIDENCE.md` | | Tài liệu này |

Dự án **không dùng git** nên không có diff hay lịch sử commit; không thể liệt kê chính xác từng dòng đã đổi.

## 7. Rủi ro chưa xử lý

1. **Telegram thật chưa thử**: mới test với bot giả lập. Cần token thật từ BotFather.
2. **Kéo-thả không dùng được bằng cảm ứng** trên điện thoại (trình duyệt không hỗ trợ kéo-thả HTML5 bằng tay). Cách thay thế: mở task, đổi trạng thái trong hộp thoại.
3. **Không có test giao diện tự động** (kiểu Playwright). Giao diện chỉ được kiểm bằng tay và bằng script; test tự động chỉ phủ phần API.
4. **Ô ngày hạn dự án**: khi tôi gõ "30122026" vào ô ngày bằng bàn phím tự động, hạn dự án hiển thị "—". Chưa rõ do cách gõ của công cụ hay lỗi app; cần bạn thử nhập ngày bằng tay.
5. **Chỉ thử trong trình duyệt Chromium** (khung của công cụ), chưa thử Safari/Firefox/điện thoại thật.
6. **Hai người dùng thao tác đồng thời thật sự** (nhiều trình duyệt cùng lúc) chưa thử; mới có kiểm tra xung đột phiên bản và test khoá DB.
7. **Triển khai**: chưa có HTTPS, giới hạn đăng nhập sai lưu trong bộ nhớ (mất khi khởi động lại), sao lưu chỉ chạy khi bạn đặt cron.
8. **Tài chính**: chưa có thuế, công nợ, hoá đơn; số liệu lãi dựa trên giờ làm × giá giờ công do admin nhập.
9. **File tải lên** chỉ kiểm tra đuôi và kích thước, không quét mã độc.
10. **Admin duy nhất quên mật khẩu** thì phải sửa database trực tiếp.
11. Bộ test Telegram/lịch (mục 1, hàng cuối) chưa được lưu vào dự án nên người khác chưa chạy lại được.
