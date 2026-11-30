# Plan: Phần mềm quản lý dự án cho agency (nội bộ)

Ký hiệu: **[Có]** = đã làm và chạy được; **[Mới]** = bổ sung trong bản cập nhật plan này, chưa code.

## 1. Mục tiêu của feature

Giúp công ty agency 7–10 người quản lý công việc, khách hàng và tiền trong một nơi duy nhất:

- Lưu thông tin khách hàng và dự án; giao việc, theo dõi trạng thái trên bảng Kanban; thấy ngay việc **bị nghẽn** và vì sao. **[Có]**
- Ghi giờ làm của từng người. **[Có]**
- Cho Ban Giám đốc xem thu, chi, chi phí nhân sự và lãi dự tính theo dự án. **[Có]**
- **[Mới] Theo dõi tình trạng chốt khách hàng** theo 4 nhóm:
  - **Dự kiến**: khách tiềm năng, chưa bắt đầu trao đổi.
  - **Đang chốt**: đang đàm phán; bắt buộc ghi *lý do đang chờ chốt* (ví dụ: chờ báo giá, chờ khách duyệt ngân sách).
  - **Đã chốt**: đã ký/đồng ý; liên kết với dự án và giá trị hợp đồng.
  - **Không chốt**: bắt buộc ghi *lý do không chốt* (ví dụ: giá cao, chọn đối thủ, hoãn kế hoạch).
- **[Mới] Thu thập dữ liệu khách hàng**: biểu mẫu nhập khách tiềm năng (nguồn khách, nhu cầu, ngân sách dự kiến, người phụ trách, ngày liên hệ tiếp theo), kèm nhập hàng loạt từ file CSV.
- **[Mới] Lịch cá nhân cho Giám đốc**: xem lịch làm việc theo ngày/tuần; **nhắc lịch mỗi sáng** và **tổng hợp công việc hoàn thành mỗi tối**.
- **[Mới] Tiền tự động cập nhật**: chi phí nhân sự và các khoản thu/chi dự kiến tự sinh từ dữ liệu có sẵn, giảm nhập tay.

Chỉ dùng nội bộ, không có tài khoản khách hàng.

## 2. Phạm vi bản đầu

**Đã có [Có]**

- Đăng ký/đăng nhập bằng email và mật khẩu; đăng ký cần mã công ty.
- 3 vai trò: Admin / Giám đốc, PM / Account, Nhân viên.
- Khách hàng, dự án, task (ưu tiên, hạn, người phụ trách).
- Bảng Kanban 4 cột; bắt buộc ghi lý do khi chuyển sang Bị nghẽn.
- Giờ làm theo dự án/task; sổ thu chi và lãi theo dự án (chỉ admin); quản lý nhân sự (chỉ admin).

**Bổ sung vào bản đầu [Mới]**

1. **Pipeline khách hàng** (chỉ Admin/PM thấy): 4 trạng thái (Dự kiến / Đang chốt / Đã chốt / Không chốt), lý do bắt buộc cho "Đang chốt" và "Không chốt", giá trị dự kiến, xác suất chốt, ngày liên hệ tiếp theo. Chuyển "Đã chốt" thì gợi ý tạo dự án và khoản thu dự kiến.
2. **Thu thập dữ liệu khách hàng (chỉ nội bộ, không form công khai)**: biểu mẫu thêm khách tiềm năng, nhập CSV, chống trùng theo email/điện thoại/tên công ty.
3. **Lịch cá nhân Giám đốc** (riêng tư, chỉ Giám đốc xem; nhắc qua **Telegram** lúc 8:00 và 18:00): lịch ngày/tuần gồm sự kiện tự nhập, hạn task, mốc dự án, ngày liên hệ khách. Màn hình **"Hôm nay"** buổi sáng (lịch + việc trọng tâm + việc nghẽn + khách cần liên hệ) và **"Tổng kết ngày"** buổi tối (việc hoàn thành, việc còn dở, giờ làm, khoản thu/chi phát sinh).
4. **Tệp đính kèm**: tải file lên task (và dự án), tải xuống, xoá file.
5. **Bình luận trên task**: viết bình luận, nhắc tên người (@).
6. **Timeline công việc**: dòng thời gian của từng task/dự án (tạo, giao, đổi trạng thái, nghẽn/gỡ nghẽn, bình luận, file).
7. **Lịch sử thay đổi (audit log)**: ghi ai sửa gì, khi nào, giá trị cũ → mới cho khách hàng, dự án, task, tài chính; admin xem được toàn bộ.
8. **Chi phí và thu chi tự động cập nhật**:
   - Chi phí nhân sự = chi phí cố định theo tháng của từng người (Giám đốc nhập), cộng theo các tháng trong kỳ; phân bổ vào dự án theo số task hoàn thành. **[Có]**
   - **[Mới]** Khi khách "Đã chốt" và tạo dự án: tự sinh các khoản **thu dự kiến** theo giá trị hợp đồng (chia đợt thanh toán do người dùng đặt).
   - **[Mới]** Khoản thu dự kiến quá hạn tự đánh dấu "trễ"; khoản đến hạn hiện trên Tổng quan và lịch Giám đốc.
   - **[Mới]** Dự án đổi sang Hoàn thành thì tự chốt số liệu và hiện lãi thực tế so với dự tính.
   - Việc xác nhận "đã thu/đã chi" do admin làm (app không đọc được ngân hàng).
   - Nhập tay vẫn được cho các khoản phát sinh (chạy ads, thuê freelancer, chi phí chung).

**Chưa làm (để bản sau)**

- Tài khoản cho khách hàng, luồng khách duyệt sản phẩm.
- Timeline dạng Gantt (timeline ở mục trên là dòng sự kiện, không phải biểu đồ Gantt).
- Form công khai cho khách tự điền.
- Báo cáo xuất Excel/PDF, hoá đơn, thuế, công nợ.
- Quên mật khẩu qua email, đăng nhập SSO.

## 3. File sẽ tạo hoặc chỉnh sửa

| File | Vai trò |
|---|---|
| `server.py` | Máy chủ Python: API, đăng nhập, phân quyền, SQLite. **[Mới]** thêm bảng/endpoint cho pipeline khách, lịch, bình luận, file, lịch sử, bộ lập lịch nhắc sáng/tối |
| `index.html` | Giao diện. **[Mới]** thêm màn hình Pipeline khách hàng, Lịch Giám đốc, Hôm nay/Tổng kết ngày, tab Bình luận/File/Timeline/Lịch sử trong chi tiết task |
| `uploads/` | **[Mới]** thư mục lưu file đính kèm (cần sao lưu cùng `data.db`) |
| `data.db` | SQLite, tự tạo |
| `plan.md` | Tài liệu này |

Vẫn không có thư viện ngoài; chạy bằng `python3 server.py`. Nếu chọn gửi nhắc qua email thì cần cấu hình SMTP qua biến môi trường (xem mục 8).

## 4. Luồng người dùng

1. **Khởi tạo / mời người / tạo dự án / làm việc / xử lý nghẽn**: như bản hiện tại **[Có]**.
2. **[Mới] Thu thập khách**: PM/Admin (hoặc người được giao) nhập khách tiềm năng bằng biểu mẫu hoặc CSV → khách vào nhóm *Dự kiến* với người phụ trách và ngày liên hệ tiếp theo.
3. **[Mới] Chốt khách**: chuyển *Dự kiến → Đang chốt* (ghi lý do chờ) → *Đã chốt* (tạo dự án, giá trị hợp đồng, các đợt thu dự kiến) hoặc *Không chốt* (ghi lý do). Mỗi lần đổi đều vào timeline và lịch sử.
4. **[Mới] Giám đốc mỗi sáng**: nhận nhắc lịch → mở "Hôm nay": lịch trong ngày, việc trọng tâm, việc đang nghẽn, khách cần liên hệ, khoản thu đến hạn.
5. **[Mới] Giám đốc mỗi tối**: nhận bản tổng kết: việc hoàn thành trong ngày, việc còn dở/trễ, tổng giờ làm, thu/chi phát sinh.
6. **[Mới] Làm việc trên task**: mở task → xem timeline → viết bình luận, @ đồng nghiệp → đính kèm file → mọi thay đổi ghi vào lịch sử.
7. **[Mới] Tài chính**: giờ làm và khoản thu dự kiến tự cập nhật; admin chỉ nhập thêm khoản phát sinh và xác nhận "đã thu/đã chi".

## 5. Data cần lưu

**Đã có [Có]**: `users`, `sessions`, `clients`, `projects`, `tasks`, `timesheets`, `finance`, `meta` (như bản trước).

**Thêm mới [Mới]**

| Bảng / trường | Nội dung |
|---|---|
| `clients` (mở rộng) | trạng thái chốt (dự kiến/đang chốt/đã chốt/không chốt), **lý do chờ chốt**, **lý do không chốt**, nguồn khách, nhu cầu, giá trị dự kiến, xác suất chốt, người phụ trách, ngày liên hệ tiếp theo, dự án liên kết |
| `client_contacts` | lịch sử các lần liên hệ khách: ngày, hình thức, nội dung, người liên hệ |
| `events` | lịch cá nhân: người sở hữu, tiêu đề, bắt đầu/kết thúc, ghi chú, nhắc trước X phút |
| `digests` | bản nhắc sáng / tổng kết tối đã tạo: người nhận, loại, ngày, nội dung, đã gửi/đã đọc |
| `tasks` (mở rộng) | trạng thái duyệt (chờ duyệt / đã duyệt / từ chối), người duyệt, lý do từ chối |
| `users` (mở rộng) | cờ Giám đốc, mã liên kết Telegram, chat id Telegram |
| `comments` | task, người viết, nội dung, người được nhắc, thời gian |
| `attachments` | task/dự án, tên file gốc, đường dẫn lưu, kích thước, loại, người tải lên, thời gian |
| `activity` | timeline + lịch sử thay đổi: đối tượng (loại, id), người làm, hành động, giá trị cũ → mới, thời gian |
| `finance` (mở rộng) | nguồn gốc khoản (nhập tay / tự sinh từ hợp đồng / tự sinh từ giờ làm), đợt thanh toán, ngày đến hạn, cờ trễ |

Quy tắc: nhật ký `activity` chỉ thêm, không sửa/xoá. File lưu trên đĩa, giới hạn kích thước và loại file. Xoá dự án xoá task, giờ làm, bình luận, file; sổ thu chi giữ lại thành "chi phí chung". Nhân sự chỉ bị khoá, không bị xoá.

## 6. Tiêu chí hoàn thành

**Giữ nguyên [Có]**

- `python3 server.py` chạy được, không cần cài thêm; người đầu tiên là admin; tối đa `MAX_USERS` tài khoản.
- Nhân viên không đọc được tài chính hay giá giờ công người khác, kể cả gọi API trực tiếp.
- Không thể chuyển task sang Bị nghẽn nếu thiếu lý do; luôn còn ít nhất một admin hoạt động; tài khoản bị khoá mất phiên ngay.
- Lãi dự tính = thu − chi (gồm dự kiến) − (giờ làm × giá giờ công), khớp tính tay.
- Giao diện dùng được trên máy tính và điện thoại, sáng/tối.

**Thay đổi quyền nhân viên [Mới]**

- **Nhân viên được tạo task nhưng không được xoá task.** Chỉ Admin và PM được xoá.
- Task do nhân viên tạo **không có người phụ trách** và ở trạng thái **"Chờ duyệt"**; chưa duyệt thì không lên bảng Kanban chính, không tính vào tiến độ.
- **Duyệt/từ chối** do Giám đốc hoặc PM của dự án làm; dự án chưa có PM thì chỉ Giám đốc duyệt. Từ chối phải ghi lý do; người tạo thấy lý do. Sau khi duyệt, PM hoặc Giám đốc giao người.
- Nhân viên không tự duyệt task của mình, kể cả khi API bị gọi trực tiếp.
- Nhân viên vẫn chỉ đổi được trạng thái task được giao cho mình; việc tạo, duyệt, từ chối đều ghi vào lịch sử.

**Tiêu chí mới [Mới]**

- Khách chuyển sang "Đang chốt" hoặc "Không chốt" mà thiếu lý do thì bị từ chối (cả ở API).
- Chuyển khách sang "Đã chốt" tạo được dự án và các khoản thu dự kiến đúng tổng giá trị hợp đồng.
- Nhập CSV báo đúng số dòng thêm mới, bỏ qua trùng, báo lỗi từng dòng sai.
- Lịch cá nhân của Giám đốc **chỉ chính Giám đốc** xem được; PM, nhân viên và admin khác đều bị 403.
- Dữ liệu thu thập khách hàng chỉ có thể nhập sau khi đăng nhập; không có đường dẫn công khai nào ghi dữ liệu.
- Bản nhắc sáng được tạo và gửi Telegram đúng giờ mỗi ngày; bản tổng kết tối liệt kê đúng các việc chuyển sang Xong trong ngày; khởi động lại server không gửi trùng.
- Bình luận, file, timeline hiển thị đúng thứ tự; file tải lên không ghi đè nhau, không chạy được như mã, tải xuống đúng tên.
- Mọi thay đổi trên khách hàng, dự án, task, tài chính đều có dòng lịch sử đúng người, đúng giá trị cũ/mới; không sửa/xoá được lịch sử.
- Chi phí nhân sự đổi ngay khi thêm/sửa/xoá giờ làm; khoản thu quá hạn tự có cờ trễ.

## 7. Test cần chạy

**Đã chạy [Có]**

- API: đăng ký, phân quyền, nghẽn thiếu lý do, giờ làm sai, tổng hợp tài chính, admin cuối cùng, khoá tài khoản.
- Duyệt tay 7 màn hình, không lỗi console.

**Cần chạy trước khi dùng thật**

- Kéo-thả task (gồm sang Bị nghẽn), đăng nhập bằng PM và Nhân viên trên giao diện, hai người sửa cùng task, điện thoại, khôi phục từ sao lưu, ký tự đặc biệt/XSS.

**Test cho phần mới [Mới]**

- Pipeline: đủ 4 trạng thái, thiếu lý do bị từ chối, chuyển "Đã chốt" sinh dự án và các khoản thu.
- CSV: file đúng, file thiếu cột, trùng, tiếng Việt có dấu, file rất lớn.
- Nhân viên: tạo task được (không người phụ trách, ở trạng thái Chờ duyệt), xoá task bị 403 (API và giao diện ẩn nút xoá), không tự duyệt được; PM của dự án và Giám đốc duyệt/từ chối được; PM của dự án khác bị chặn; dự án chưa có PM thì chỉ Giám đốc duyệt.
- Telegram: bot gửi đúng người, token sai/hết mạng không làm sập server, liên kết tài khoản bằng mã một lần.
- Lịch/nhắc: giả lập đổi giờ hệ thống để kiểm tra nhắc 8h sáng và tổng kết tối; múi giờ Việt Nam; khởi động lại không trùng.
- Bình luận/file/lịch sử: file quá lớn, sai loại, tên file lạ (`../`, ký tự Unicode), tải xuống, nhắc @ đúng người, lịch sử không sửa được.
- Tiền tự động: thêm/sửa/xoá giờ làm, đổi giá giờ công, đổi giá trị hợp đồng, khoản đến hạn quá hạn; đối chiếu tay với số trên màn hình Tài chính.
- Phân quyền lịch Giám đốc và tài chính trên mọi API mới.

## 8. Rủi ro / phần cần người duyệt

**Đã chốt với bạn**

1. Nhắc sáng và tổng kết tối gửi qua **Telegram** (đồng thời xem được trong app, mục "Hôm nay"). Giờ mặc định 8:00 và 18:00 giờ Việt Nam.
2. Thu thập dữ liệu khách hàng **chỉ dùng nội bộ**: biểu mẫu sau đăng nhập và nhập CSV; **không có form công khai**.
3. Lịch cá nhân **chỉ riêng Giám đốc xem được**; PM và nhân viên không xem, kể cả lịch trống-bận.
4. **Nhân viên tạo task: không cần giao người**, nhưng task phải được **Giám đốc hoặc PM của dự án duyệt**; dự án chưa có PM thì Giám đốc duyệt.
5. Thu chi tự động như mục 2; việc đánh dấu "đã thu/đã chi" vẫn do admin xác nhận.

**Việc bạn cần làm / xác nhận thêm**

- **Telegram:** tạo bot qua BotFather, đưa token cho người cài server (đặt biến môi trường `TELEGRAM_BOT_TOKEN`, không lưu trong mã nguồn). Giám đốc nhắn bot một lần để liên kết tài khoản.
- Hiểu "không cần giao" ở mục 4 là *nhân viên không phải chọn người phụ trách khi tạo task*; sau khi được duyệt, PM hoặc Giám đốc giao người. Nếu ý bạn là khác thì báo lại.
- Hiểu "Giám đốc" là tài khoản vai trò Admin. Nếu có nhiều admin, chỉ người được đặt làm Giám đốc mới thấy lịch riêng và nhận nhắc Telegram.
- Người cài server cần giữ ổn định chạy 24/7 để nhắc đúng giờ.
- Giới hạn file đính kèm: đề xuất 20 MB/file; xác nhận hoặc đổi.
- Dữ liệu cá nhân khách hàng: đề xuất chỉ Admin và PM xem; xác nhận.

**Rủi ro kỹ thuật**

- Bộ lập lịch nhắc chạy trong tiến trình server: server tắt thì không nhắc. Cần chạy server liên tục (hoặc dịch vụ nền).
- File đính kèm và `data.db` phải sao lưu cùng nhau; file có thể chứa dữ liệu nhạy cảm của khách.
- File tải lên là nguồn rủi ro bảo mật (đổi tên, tải mã độc, tên đường dẫn). Cần kiểm tra loại file, đặt tên lưu ngẫu nhiên, không cho thực thi.
- Lịch sử thay đổi làm tăng dung lượng DB theo thời gian; chấp nhận được với 10 người.
- Gửi email cần lưu thông tin SMTP trong biến môi trường, không đưa vào mã nguồn.
- Phạm vi đã rộng hơn đáng kể so với bản đầu; nên chia làm các đợt: (1) pipeline khách + thu thập data, (2) bình luận/file/timeline/lịch sử + quyền nhân viên, (3) lịch Giám đốc + nhắc sáng/tối, (4) thu chi tự động.
- Hiện chưa có HTTPS, chưa có quên mật khẩu, mã công ty dùng chung (như bản trước).

## 9. Lộ trình theo lát cắt chạy được

Mỗi bước kết thúc bằng một bản **chạy được và demo được**, không để dở dang. Cả 4 đợt ở mục 8 đều đi qua 5 bước này; nền tảng (Bước 1–3) đã xong cho phần lõi, nên các đợt mới chủ yếu làm lại Bước 2–5 cho từng tính năng.

| Bước | Nội dung | Tình trạng |
|---|---|---|
| 1. Khung project + giao diện chính | `server.py`, `index.html`, đăng nhập, menu theo vai trò, 7 màn hình | **[Có]** |
| 2. Một flow cốt lõi chạy từ đầu đến cuối | Tạo dự án → tạo task → giao người → kéo sang Bị nghẽn (có lý do) → thấy trên Tổng quan | **[Có]** |
| 3. Dữ liệu thật / database | SQLite, phân quyền ở server, tài chính tự tính từ giờ làm | **[Có]** |
| 4. Lỗi và trạng thái rỗng | Thông báo lỗi tiếng Việt, hộp thoại lỗi, bảng "Chưa có dữ liệu" | **Một phần**: còn thiếu màn hình rỗng có hướng dẫn, mất mạng, phiên hết hạn, hai người sửa cùng lúc |
| 5. Hoàn thiện UI, mobile, edge case | Sáng/tối, bố cục hẹp | **Một phần**: chưa thử điện thoại thật, kéo-thả bằng chuột, ký tự đặc biệt |

### Các đợt tính năng mới, mỗi đợt đi qua 5 bước

**Đợt 1: Pipeline khách hàng + thu thập dữ liệu (nội bộ)** — **[Có]** đã làm xong 5 bước (còn thiếu: lịch sử thay đổi/audit log ở đợt 2, kéo-thả bằng chuột chưa thử tay)
- Bước 1: thêm mục "Pipeline" vào menu (Admin/PM); bảng cột Dự kiến / Đang chốt / Đã chốt / Không chốt, dữ liệu mẫu cố định, chưa nối server.
- Bước 2: flow đầy đủ: thêm khách → chuyển Đang chốt (ghi lý do chờ) → Đã chốt hoặc Không chốt (ghi lý do), chạy trên dữ liệu thật.
- Bước 3: mở rộng bảng `clients`, thêm `client_contacts`; lý do bắt buộc kiểm tra ở API; nhập CSV, chống trùng.
- Bước 4: báo lỗi từng dòng CSV; trạng thái rỗng ("Chưa có khách tiềm năng, thêm khách đầu tiên"); thiếu lý do thì chặn.
- Bước 5: điện thoại, lọc/tìm kiếm, khách trùng, tiếng Việt có dấu, file CSV lớn.

**Đợt 2: Bình luận, file, timeline, lịch sử thay đổi, task chờ duyệt** — **[Có]** đã làm xong 5 bước (chưa thử tay: kéo-thả, điện thoại thật, file lớn trên mạng chậm)
- Bước 1: tab Bình luận / File / Timeline / Lịch sử trong hộp thoại task (khung, dữ liệu giả).
- Bước 2: flow: nhân viên tạo task (Chờ duyệt) → PM/Giám đốc duyệt → giao người → bình luận → đính kèm file.
- Bước 3: bảng `comments`, `attachments`, `activity`, cột duyệt trên `tasks`, thư mục `uploads/`.
- Bước 4: file quá lớn/sai loại, bình luận rỗng, trạng thái rỗng của từng tab, duyệt khi PM vắng.
- Bước 5: tên file lạ, @ nhắc tên, phân quyền chặt, thử trên điện thoại.

**Đợt 3: Lịch Giám đốc + nhắc Telegram** — **[Có]** đã làm xong 5 bước; đã test với Telegram giả lập, **chưa thử với bot Telegram thật** (cần token từ BotFather)
- Bước 1: màn hình Lịch (ngày/tuần) chỉ Giám đốc thấy, sự kiện mẫu.
- Bước 2: flow: tạo sự kiện → xem "Hôm nay" → xem "Tổng kết ngày" trong app.
- Bước 3: bảng `events`, `digests`; bộ lập lịch 8:00/18:00; liên kết Telegram bằng mã một lần.
- Bước 4: Telegram lỗi/token sai/mất mạng không làm sập server; ngày không có gì thì hiện thông điệp rỗng; không gửi trùng khi khởi động lại.
- Bước 5: múi giờ Việt Nam, đổi giờ nhắc, bản nhắc dài, điện thoại.

**Đợt 4: Thu chi tự động** — **[Có]** đã làm xong 5 bước (chưa thử tay: điện thoại thật; chưa có thuế/công nợ như đã ghi ở phạm vi)
- Bước 1: cột nguồn gốc/đợt thanh toán/trạng thái trễ trên màn hình Tài chính.
- Bước 2: flow: khách Đã chốt → tạo dự án + các đợt thu dự kiến → admin xác nhận đã thu.
- Bước 3: mở rộng bảng `finance`; tính lại tự động khi đổi giờ làm, giá giờ công, giá trị hợp đồng.
- Bước 4: tổng các đợt khác giá trị hợp đồng, dự án chưa có hợp đồng, khoản quá hạn.
- Bước 5: đối chiếu số liệu với tính tay, làm tròn tiền, hợp đồng đổi giữa chừng.

### Quy tắc làm việc
- Chỉ bắt đầu bước sau khi bước trước chạy được và đã thử trên trình duyệt.
- Cuối mỗi bước: chạy lại test của mục 7 liên quan, ghi kết quả; chưa thử được gì thì ghi rõ.
- Một đợt xong mới sang đợt kế; không làm song song hai đợt cùng sửa `server.py`/`index.html`.

### Đợt 5: Hoàn chỉnh và sửa lỗi — **[Có]**
- Sửa lỗi treo: bộ lập lịch giữ khoá database khi gọi Telegram chậm, làm mọi thao tác lưu bị treo hoặc lỗi. Nay nhả khoá trước khi gọi mạng; database chuyển sang chế độ WAL, chờ khoá tối đa 15 giây.
- Fuzz API (8.607 request sai định dạng): sửa lỗi 500 duy nhất (id số quá lớn); Content-Length sai trả 400.
- Bảo mật cơ bản: giới hạn đăng nhập/đăng ký sai (8 lần/10 phút), header bảo mật và CSP, cờ cookie Secure, đổi mật khẩu của chính mình (đăng xuất thiết bị khác).
- Hai người sửa cùng lúc: báo xung đột thay vì ghi đè âm thầm.
- Hết phiên đăng nhập: có thông báo rõ.
- Hộp thoại task: nút Lưu/Huỷ và thông báo lỗi nằm ngay dưới phần nhập (trước đó bị đẩy xuống dưới tab Bình luận).
- Sao lưu/khôi phục: `python3 server.py --backup`; đã thử khôi phục từ file sao lưu. Thêm README.md.
- Cổng bị chiếm: báo lỗi dễ hiểu thay vì traceback.
- Chưa giải quyết: kéo-thả không dùng được bằng cảm ứng (trên điện thoại đổi trạng thái trong hộp thoại); kéo chuột tự động trong môi trường test không kích hoạt được kéo-thả gốc nên chỉ kiểm tra bằng chuỗi sự kiện kéo-thả.
