#!/usr/bin/env python3
"""Bộ test API có assert. Tự khởi động server trên cổng trống với CSDL tạm, chạy xong tự dọn.

Chạy:  python3 tests/test_api.py      (thoát với mã 1 nếu có test hỏng)
"""
import http.cookiejar, json, os, socket, sqlite3, subprocess, sys, tempfile, time, urllib.request, zipfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = []


def check(name, cond, extra=""):
    RESULTS.append((name, bool(cond), extra))
    print(("  ok   " if cond else "  LỖI ") + name + (f"  [{extra}]" if not cond and extra else ""))


def client(base):
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

    def call(method, path, body=None, raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(base + path, method=method, data=data, headers={"Content-Type": "application/json"})
        try:
            r = op.open(req)
            payload = r.read()
            try:
                return r.status, json.loads(payload), r.headers
            except ValueError:
                return r.status, payload, r.headers
        except urllib.error.HTTPError as e:
            raw_body = e.read()
            try:
                return e.code, json.loads(raw_body or b"{}"), e.headers
            except ValueError:
                return e.code, raw_body, e.headers
    return call


def main():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    tmp = tempfile.TemporaryDirectory()
    env = dict(os.environ, DB_PATH=tmp.name + "/t.db", UPLOAD_DIR=tmp.name + "/up", TEAM_CODE="c0de", PORT=str(port),
               NO_SCHEDULER="1", PUSH_ALLOW_HTTP="1", MAX_FILE_MB="1", TELEGRAM_BOT_TOKEN="", CALENDAR_API_KEY="khoa-thu-nghiem-lich-0123456789", REPORT_API_KEY="khoa-bao-cao-thu-nghiem-0123456789", FINANCE_ADD_KEY="khoa-ghi-thu-chi-thu-nghiem-0123456789")
    proc = subprocess.Popen([sys.executable, "server.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    B = f"http://127.0.0.1:{port}/api/"
    try:
        run(B, env, tmp.name)
    finally:
        proc.terminate(); proc.wait(); tmp.cleanup()
    bad = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(bad)}/{len(RESULTS)} test đạt")
    sys.exit(1 if bad else 0)


def run(B, env, tmp):
    adm, pm, pm2, st, st2 = (client(B) for _ in range(5))
    today = date.today(); iso = lambda d: d.isoformat()
    base = None  # khách nền, tạo sau khi đăng ký tài khoản
    SCOPE = "Thiết kế bộ nhận diện, website và nội dung truyền thông ra mắt"
    def proj(c, **kw):
        d = {"name": "Dự án thử", "client_id": base["id"], "pm_id": 2, "start_date": "2026-01-01", "end_date": "2026-12-31",
             "duration_type": "short", "deal_status": "won", "budget": 1_000_000, "scope": SCOPE}
        d.update(kw)
        return c("POST", "projects", d)

    print("Đăng ký và vai trò")
    check("đăng ký sai mã công ty bị từ chối", client(B)("POST", "signup", {"name": "X", "email": "x@x.vn", "password": "matkhau123", "code": "sai"})[0] == 403)
    for c, n in ((adm, "Admin"), (pm, "PM1"), (pm2, "PM2"), (st, "Lan"), (st2, "Minh")):
        c("POST", "signup", {"name": n, "email": n + "@x.vn", "password": "matkhau123", "code": "c0de"})
    check("người đầu tiên là admin và Giám đốc", adm("GET", "me")[1]["user"]["role"] == "admin" and adm("GET", "me")[1]["user"]["is_director"] == 1)
    check("người sau là nhân viên", st("GET", "me")[1]["user"]["role"] == "staff")
    adm("PATCH", "users/2", {"role": "pm"}); adm("PATCH", "users/3", {"role": "pm"})
    pm("POST", "login", {"email": "PM1@x.vn", "password": "matkhau123"}); pm2("POST", "login", {"email": "PM2@x.vn", "password": "matkhau123"})
    adm("PATCH", "users/4", {"monthly_cost": 30_000_000})
    check("không thể hạ admin cuối cùng", adm("PATCH", "users/1", {"role": "staff"})[0] == 400)
    check("nhân viên không thấy chi phí cố định/email người khác", "monthly_cost" not in st("GET", "users")[1][0] and "monthly_cost" in adm("GET", "users")[1][0])

    base = adm("POST", "clients", {"name": "Khách nền", "stage": "won"})[1]
    print("Phân quyền")
    _, p1, _ = proj(pm, name="Web A", budget=100_000_000, end_date=iso(today + timedelta(days=30)), start_date=iso(today - timedelta(days=10)))
    _, p0, _ = proj(adm, name="Do Giám đốc làm PM", pm_id=1, budget=5_000_000)
    check("nhân viên không tạo được dự án", st("POST", "projects", {"name": "x"})[0] == 403)
    check("nhân viên không đọc được tài chính", st("GET", "finance")[0] == 403 and st("GET", "finance/summary")[0] == 403)
    check("PM không đọc được tài chính", pm("GET", "finance")[0] == 403)
    check("nhân viên không đọc được pipeline khách", st("GET", "client_contacts")[0] == 403 and st("POST", "clients", {"name": "Z"})[0] == 403)
    check("nhân viên không xem được lịch sử toàn bộ", st("GET", "activity")[0] == 403)

    print("Task, nghẽn, duyệt")
    _, t, _ = pm("POST", "tasks", {"project_id": p1["id"], "title": "Thiết kế", "assignee_id": 4})
    check("chuyển Bị nghẽn thiếu lý do bị từ chối", pm("PATCH", f"tasks/{t['id']}", {"status": "blocked"})[0] == 400)
    check("chuyển Bị nghẽn có lý do được", pm("PATCH", f"tasks/{t['id']}", {"status": "blocked", "blocked_reason": "Chờ brief"})[1]["blocked_since"])
    check("nhân viên chỉ đổi được trạng thái task của mình", st("PATCH", f"tasks/{t['id']}", {"status": "doing", "title": "hack"})[1]["title"] == "Thiết kế")
    check("nhân viên không xoá được task", st("DELETE", f"tasks/{t['id']}")[0] == 403)
    _, prop, _ = st("POST", "tasks", {"project_id": p1["id"], "title": "Đề xuất", "assignee_id": 5, "status": "doing"})
    check("task nhân viên tạo: tự duyệt, tự nhận làm, bỏ qua assignee/status gửi lên", prop["approval"] == "approved" and prop["assignee_id"] == st("GET", "me")[1]["user"]["id"] and prop["status"] == "doing")
    check("đã bỏ trạng thái Cần làm: tạo task không chọn hoặc chọn todo đều thành Đang làm",
          pm("POST", "tasks", {"project_id": p1["id"], "title": "Không chọn"})[1]["status"] == "doing" and pm("POST", "tasks", {"project_id": p1["id"], "title": "Chọn todo", "status": "todo"})[1]["status"] == "doing")
    check("task nhân viên tự tạo hiện ngay cho Admin/PM", any(x["id"] == prop["id"] for x in pm("GET", "tasks")[1]))
    check("task đã tự duyệt: không cần/không duyệt lại được", pm("POST", f"tasks/{prop['id']}/approve", {})[0] in (400, 409))
    check("nhân viên tự sửa được trạng thái task của mình", st("PATCH", f"tasks/{prop['id']}", {"status": "doing", "_ver": prop["updated_at"]})[1]["status"] == "doing")
    _, prop0, _ = st("POST", "tasks", {"project_id": p0["id"], "title": "Dự án chưa có PM"})
    check("task nhân viên tạo ở dự án chưa có PM cũng tự duyệt", prop0["approval"] == "approved")

    print("Khách hàng / pipeline")
    _, c1, _ = adm("POST", "clients", {"name": "Công ty A", "email": "a@a.vn", "phone": "0901 234 567"})
    check("đang chốt thiếu lý do bị từ chối", adm("PATCH", f"clients/{c1['id']}", {"stage": "negotiating"})[0] == 400)
    check("không chốt thiếu lý do bị từ chối", adm("PATCH", f"clients/{c1['id']}", {"stage": "lost"})[0] == 400)
    check("chống trùng tên/email/điện thoại", all(adm("POST", "clients", b)[0] == 409 for b in ({"name": "công ty a"}, {"name": "B", "email": "A@a.vn"}, {"name": "C", "phone": "0901234567"})))
    code, imp, _ = adm("POST", "clients/import", {"csv": "Tên,Email,Giá trị dự kiến\nCông ty D,d@d.vn,20.000.000\nCông ty A,,\n,x@x.vn,\nE,e@e.vn,abc\n"})
    check("nhập CSV: thêm 1, bỏ qua 3 dòng lỗi/trùng", imp["added"] == 1 and len(imp["skipped"]) == 3, str(imp))
    check("nhân viên chỉ thấy tên khách đã chốt hoặc có dự án", st("GET", "clients")[1] == [{"id": base["id"], "name": "Khách nền"}])
    _, pcl, _ = proj(adm, name="Dự án cho khách chưa chốt", client_id=c1["id"], deal_status="unsure")
    check("dự án gắn được với khách chưa chốt", pcl["client_id"] == c1["id"])
    check("nhân viên thấy tên khách có dự án nhưng không lộ dữ liệu pipeline", st("GET", "clients")[1] == [{"id": c1["id"], "name": "Công ty A"}, {"id": base["id"], "name": "Khách nền"}])

    print("Tài chính tự động")
    rows = lambda pid: [r for r in adm("GET", "finance")[1] if r["project_id"] == pid and r["source"] == "contract"]
    check("có giá trị hợp đồng thì tự sinh khoản thu 100%", len(rows(p1["id"])) == 1 and rows(p1["id"])[0]["amount"] == 100_000_000)
    check("chia đợt sai tổng bị từ chối", adm("POST", f"projects/{p1['id']}/schedule", {"installments": [{"amount": 30_000_000}, {"amount": 60_000_000}]})[0] == 400)
    ok = adm("POST", f"projects/{p1['id']}/schedule", {"installments": [{"label": "Đợt 1", "amount": 30_000_000, "due_date": iso(today - timedelta(days=3))}, {"label": "Đợt 2", "amount": 70_000_000, "due_date": iso(today + timedelta(days=20))}]})
    check("chia đợt đúng tổng được", ok[0] == 200 and sum(r["amount"] for r in rows(p1["id"])) == 100_000_000)
    check("PM không chia đợt được", pm("POST", f"projects/{p1['id']}/schedule", {"installments": [{"amount": 1}]})[0] == 403)
    summ = lambda: [r for r in adm("GET", "finance/summary")[1]["by_project"] if r["project_id"] == p1["id"]][0]
    check("khoản thu quá hạn được tính trễ", summ()["overdue_income"] == 30_000_000)
    first = [r for r in rows(p1["id"]) if r["category"] == "Đợt 1"][0]
    adm("PATCH", f"finance/{first['id']}", {"status": "paid", "entry_date": iso(today)})
    check("đánh dấu đã thu: hết trễ", summ()["overdue_income"] == 0 and summ()["income_paid"] == 30_000_000)
    pm("PATCH", f"projects/{p1['id']}", {"budget": 120_000_000})
    check("tăng hợp đồng: tổng đợt khớp 120 triệu", sum(r["amount"] for r in rows(p1["id"])) == 120_000_000)
    pm("PATCH", f"projects/{p1['id']}", {"budget": 90_000_000})
    check("giảm hợp đồng: tổng đợt khớp 90 triệu", sum(r["amount"] for r in rows(p1["id"])) == 90_000_000)
    pm("PATCH", f"projects/{p1['id']}", {"end_date": iso(today + timedelta(days=20))})
    pm("PATCH", f"projects/{p1['id']}", {"end_date": iso(today + timedelta(days=50))})
    check("đổi hạn dự án: đợt chưa thu theo hạn cũ đổi theo hạn mới, đợt đã thu giữ nguyên",
          [r["due_date"] for r in rows(p1["id"]) if r["status"] == "planned" and r["category"] == "Đợt 2"] == [iso(today + timedelta(days=50))]
          and [r["due_date"] for r in rows(p1["id"]) if r["status"] == "paid"] == [iso(today - timedelta(days=3))])
    check("giờ làm sai (30 giờ) bị từ chối", st("POST", "timesheets", {"project_id": p1["id"], "work_date": iso(today), "hours": 30})[0] == 400)
    st("POST", "timesheets", {"project_id": p1["id"], "work_date": iso(today), "hours": 10})
    mfirst, mlast = today.replace(day=1), (today.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    summm = lambda: [r for r in adm("GET", f"finance/summary?from={iso(mfirst)}&to={iso(mlast)}")[1]["by_project"] if r["project_id"] == p1["id"]][0]
    frac = ((mlast - today).days + 1) / mlast.day  # dữ liệu đầu tiên của bài test là hôm nay nên tháng này chỉ tính từ hôm nay
    check("tháng đã có khoản lương tự tạo: giá vốn là đủ 30 triệu, chưa trả nên chưa tính tiền đã chi", summm()["labor"] == 30_000_000 and summm()["labor_cash"] == 0 and summm()["hours"] == 10, str(summm()))
    adm("POST", "finance", {"project_id": p1["id"], "kind": "expense", "amount": 8_000_000, "status": "paid", "entry_date": iso(today)})
    pm("PATCH", f"projects/{p1['id']}", {"status": "done"})
    cl = [c for c in adm("GET", "finance/summary")[1]["closings"] if c["project_id"] == p1["id"]]
    check("hoàn thành dự án: chốt số liệu đúng", cl and cl[0]["income_paid"] == 30_000_000 and cl[0]["expense_paid"] == 8_000_000 and cl[0]["labor"] > 0)
    pm("PATCH", f"projects/{p1['id']}", {"status": "active"})
    check("mở lại dự án: bỏ số liệu chốt", not [c for c in adm("GET", "finance/summary")[1]["closings"] if c["project_id"] == p1["id"]])

    print("Bình luận, file, lịch sử")
    _, cm, _ = st("POST", "comments", {"task_id": t["id"], "body": "Chào @Admin và @minh"})
    check("bình luận nhận diện @nhắc tên", cm["mentions"] == [1, 5])
    check("chỉ tác giả/admin xoá bình luận", st2("DELETE", f"comments/{cm['id']}")[0] == 403 and adm("DELETE", f"comments/{cm['id']}")[0] == 200)
    up = adm("POST", f"files?task_id={t['id']}&name=bao-gia.pdf", raw=b"%PDF-1.4 x")
    check("tải file lên", up[0] == 201 and up[1]["filename"] == "bao-gia.pdf")
    check("chặn đuôi file nguy hiểm", adm("POST", f"files?task_id={t['id']}&name=virus.exe", raw=b"MZ")[0] == 400)
    check("chặn file quá 1 MB (đã đặt giới hạn test)", adm("POST", f"files?task_id={t['id']}&name=big.zip", raw=b"0" * (2 * 1024 * 1024))[0] == 413)
    tr = adm("POST", f"files?task_id={t['id']}&name=../../etc/passwd.txt", raw=b"x")
    check("tên file chứa ../ bị làm sạch", tr[0] == 201 and tr[1]["filename"] == "passwd.txt")
    d = st("GET", f"files/{up[1]['id']}")
    check("tải xuống luôn dạng đính kèm, không đoán kiểu", d[0] == 200 and d[2]["Content-Disposition"].startswith("attachment") and d[2]["Content-Type"] == "application/octet-stream")
    check("nhân viên không xoá file của người khác", st("DELETE", f"files/{up[1]['id']}")[0] == 403)
    acts = [a["action"] for a in st("GET", f"activity?entity=task&id={t['id']}")[1]]
    check("timeline ghi tạo, nghẽn, bình luận, file", {"create", "update", "comment", "attach"} <= set(acts), str(acts))
    check("timeline dự án không lộ khoản tài chính", {a["entity"] for a in st("GET", f"activity?entity=project&id={p1['id']}")[1]} <= {"task", "project"})
    check("lịch sử thay đổi tài chính admin xem được", any(a["action"] == "close" for a in adm("GET", "activity?entity=finance")[1]))

    print("Lịch Giám đốc")
    def ext(body, key="khoa-thu-nghiem-lich-0123456789"):
        rq = urllib.request.Request(B + "ext/events", method="POST", data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + key} if key else {})})
        try:
            r = urllib.request.urlopen(rq); return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")
    e1 = ext({"title": "Họp khách ABC", "start_at": "2026-12-02T10:00", "remind_min": 30})
    check("thêm lịch bằng khoá riêng: vào lịch của Giám đốc", e1[0] == 201 and e1[1]["title"] == "Họp khách ABC" and any(x["id"] == e1[1]["id"] and x["start_at"] == "2026-12-02T10:00" and x["remind_min"] == 30 for x in adm("GET", "events")[1]))
    check("thêm lịch không kèm khoá bị từ chối", ext({"title": "X", "start_at": "2026-12-02T10:00"}, key=None)[0] == 401)
    check("thêm lịch sai dữ liệu bị từ chối (thiếu giờ, giờ kết thúc trước giờ bắt đầu)", ext({"title": "X"})[0] == 400 and ext({"title": "X", "start_at": "2026-12-02T10:00", "end_at": "2026-12-02T09:00"})[0] == 400)
    check("khoá riêng chỉ thêm được, không xem được lịch", client(B)("GET", "events")[0] == 401)
    def extx(method, path, body=None, key="khoa-thu-nghiem-lich-0123456789"):
        rq = urllib.request.Request(B + path, method=method, data=json.dumps(body).encode() if body is not None else None, headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + key} if key else {})})
        try:
            r = urllib.request.urlopen(rq); return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")
    check("khoá lịch liệt kê được sự kiện (để tìm id)", any(x["id"] == e1[1]["id"] for x in extx("GET", "ext/events?from=2026-12-02&to=2026-12-02")[1]))
    check("liệt kê/sửa/xoá lịch không kèm khoá bị từ chối", extx("GET", "ext/events", key=None)[0] == 401 and extx("DELETE", f"ext/events/{e1[1]['id']}", key=None)[0] == 401)
    ed = extx("PATCH", f"ext/events/{e1[1]['id']}", {"start_at": "2026-12-02T11:30"})
    check("sửa giờ sự kiện bằng khoá lịch, đặt lại nhắc", ed[0] == 200 and ed[1]["start_at"] == "2026-12-02T11:30" and ed[1]["title"] == "Họp khách ABC")
    check("sửa sai (giờ kết thúc trước giờ bắt đầu) bị từ chối", extx("PATCH", f"ext/events/{e1[1]['id']}", {"end_at": "2026-12-02T09:00"})[0] == 400)
    check("khoá lịch đánh dấu hoàn thành", extx("PATCH", f"ext/events/{e1[1]['id']}", {"done": 1})[1].get("done") == 1)
    check("xoá sự kiện bằng khoá lịch", extx("DELETE", f"ext/events/{e1[1]['id']}")[0] == 200 and not any(x["id"] == e1[1]["id"] for x in adm("GET", "events")[1]))
    check("xoá sự kiện không tồn tại báo 404", extx("DELETE", "ext/events/99999")[0] == 404)
    check("sai khoá nhiều lần bị giới hạn (429)", [ext({"title": "X", "start_at": "2026-12-02T10:00"}, key="sai-khoa-" + str(i))[0] for i in range(9)][-1] == 429)
    adm("PATCH", "users/2", {"role": "admin"}); pm("POST", "login", {"email": "PM1@x.vn", "password": "matkhau123"})
    check("admin không phải Giám đốc không xem được lịch", pm("GET", "events")[0] == 403 and pm("GET", "director/info")[0] == 403)
    check("nhân viên không xem được lịch", st("GET", "events")[0] == 403)
    check("sự kiện kết thúc trước khi bắt đầu bị từ chối", adm("POST", "events", {"title": "x", "start_at": iso(today) + "T09:00", "end_at": iso(today) + "T08:00"})[0] == 400)
    check("tạo sự kiện hợp lệ", adm("POST", "events", {"title": "Họp", "start_at": iso(today) + "T09:00", "remind_min": 15})[0] == 201)
    check("liên kết Telegram bằng Chat ID: sai bị từ chối", adm("POST", "director/telegram/chatid", {"chat_id": "abc"})[0] == 400 and adm("POST", "director/telegram/chatid", {"chat_id": "12"})[0] == 400)
    check("liên kết Telegram bằng Chat ID: đúng thì lưu", adm("POST", "director/telegram/chatid", {"chat_id": "123456789"})[0] == 200 and adm("GET", "director/info")[1]["linked"] is True)
    check("người không phải Giám đốc không đặt được Chat ID", pm("POST", "director/telegram/chatid", {"chat_id": "123456789"})[0] == 403)
    adm("DELETE", "director/telegram")
    check("giờ nhắc sai định dạng bị từ chối", adm("PATCH", "director/settings", {"morning_at": "25:99"})[0] == 400)
    pm2("POST", "login", {"email": "PM2@x.vn", "password": "matkhau123"})
    _, tb, _ = adm("POST", "tasks", {"project_id": p0["id"], "title": "Việc nghẽn mới", "status": "blocked", "blocked_reason": "Chờ brief"})
    brief = adm("GET", f"director/brief?kind=morning&day={iso(today)}")[1]
    check("bản nhắc sáng có lịch hôm nay và task nghẽn", any("09:00 Họp" in i for s in brief["sections"] for i in s["items"]) and any("Chờ brief" in i for s in brief["sections"] for i in s["items"]))

    print("Khoá báo cáo (chỉ đọc)")
    def rep(path="ext/report", key="khoa-bao-cao-thu-nghiem-0123456789", method="GET"):
        rq = urllib.request.Request(B + path, method=method, data=b"{}" if method != "GET" else None, headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + key} if key else {})})
        try:
            r = urllib.request.urlopen(rq); return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")
    rp = rep()
    check("khoá báo cáo trả số liệu tổng hợp", rp[0] == 200 and {"projects", "tasks", "finance", "clients"} <= set(rp[1]) and rp[1]["tasks"]["overdue"] is not None)
    _, td, _ = adm("POST", "tasks", {"project_id": p0["id"], "title": "Việc xong hôm nay", "status": "done"})
    names = lambda: [x["title"] for x in rep()[1]["tasks"]["done_today"]]
    check("báo cáo liệt kê task xong hôm nay", "Việc xong hôm nay" in names() and "Việc nghẽn mới" not in names(), str(names()))
    check("báo cáo không chứa email, điện thoại hay lương", not any(w in json.dumps(rp[1]) for w in ("@x.vn", "monthly_cost", "password")))
    items = rp[1]["finance"]["income_items"]
    check("báo cáo liệt kê khoản thu theo khách và dự án", isinstance(items, list) and all({"client", "project", "amount", "status", "date"} <= set(x) for x in items)
          and sum(x["amount"] for x in items if x["status"] == "paid") == rp[1]["finance"]["income_paid_this_month"], str(items))
    fi = rp[1]["finance"]
    check("báo cáo có danh sách khoản chi và P&L của tháng", isinstance(fi["expense_items"], list) and fi["pnl_month"]["m"] == date.today().isoformat()[:7]
          and {"revenue", "cogs", "profit", "cash_out"} <= set(fi["pnl_month"]), str(fi.get("pnl_month")))
    check("khoá báo cáo chỉ đọc (POST bị từ chối)", rep(method="POST")[0] in (404, 405, 401, 403))
    check("khoá lịch không mở được báo cáo", rep(key="khoa-thu-nghiem-lich-0123456789")[0] == 401 and rep(key=None)[0] == 401)
    check("khoá báo cáo không sửa được lịch", extx("GET", "ext/events", key="khoa-bao-cao-thu-nghiem-0123456789")[0] in (401, 429))

    print("Khoá ghi thu chi (chỉ thêm)")
    def fin(body, key="khoa-ghi-thu-chi-thu-nghiem-0123456789", method="POST"):
        return rep("ext/finance", key, method) if body is None else post_fin(body, key)

    def post_fin(body, key):
        rq = urllib.request.Request(B + "ext/finance", method="POST", data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
        try:
            r = urllib.request.urlopen(rq); return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")
    count = lambda: len(adm("GET", "finance")[1])
    pj_f = next(x for x in adm("GET", "projects")[1] if x["name"] == "Web A")
    n0 = count()
    spend = {"kind": "expense", "amount": 512345, "category": "In ấn", "project": "web a"}
    dr = post_fin(spend, "khoa-ghi-thu-chi-thu-nghiem-0123456789")
    check("chưa xác nhận thì chỉ trả bản nháp", dr[0] == 200 and dr[1]["saved"] is False and dr[1]["draft"]["project"] == "Web A" and count() == n0, str(dr))
    ok = fin({**spend, "confirm": True})
    row = next((x for x in adm("GET", "finance")[1] if x["id"] == ok[1].get("id")), {})
    check("xác nhận thì ghi đúng khoản chi", ok[0] == 201 and count() == n0 + 1 and row.get("project_id") == pj_f["id"] and row.get("status") == "paid" and row.get("entry_date"), str(ok))
    check("gửi lại ngay khoản y hệt bị chặn", fin({**spend, "confirm": True})[0] == 409 and count() == n0 + 1)
    check("bản nháp cảnh báo khoản trùng số tiền", len(fin(spend)[1]["similar"]) == 1)
    check("dự án không có, lương, số tiền 0, thiếu hạn đều bị từ chối", [fin(x)[0] for x in (
        {**spend, "project": "không có"}, {**spend, "exp_type": "salary"}, {**spend, "amount": 0}, {**spend, "status": "planned"})] == [400] * 4 and count() == n0 + 1)
    check("khoá khác không ghi được thu chi", fin(spend, key="khoa-bao-cao-thu-nghiem-0123456789")[0] == 401)
    check("khoá ghi thu chi không đọc được báo cáo", rep(key="khoa-ghi-thu-chi-thu-nghiem-0123456789")[0] in (401, 429))

    print("Sửa task qua khoá ghi")
    def et(body, key="khoa-ghi-thu-chi-thu-nghiem-0123456789"):
        rq = urllib.request.Request(B + "ext/task", method="POST", data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
        try:
            r = urllib.request.urlopen(rq); return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")
    tk = adm("POST", "tasks", {"project_id": pj_f["id"], "title": "Bài  Giáng Sinh", "due_date": "2026-12-24"})[1]
    one = lambda: next(x for x in adm("GET", "tasks")[1] if x["id"] == tk["id"])
    ch = {"task": "bài giáng sinh", "due_date": "2026-12-23"}
    pv = et(ch)
    check("sửa task: chưa xác nhận thì không đổi", pv[0] == 200 and pv[1]["saved"] is False and pv[1]["changes"]["due_date"] == ["2026-12-24", "2026-12-23"] and one()["due_date"] == "2026-12-24", str(pv))
    check("sửa task: xác nhận thì đổi hạn", et({**ch, "confirm": True})[1].get("saved") is True and one()["due_date"] == "2026-12-23" and one()["status"] == "doing")
    check("sửa task: báo xong có ngày hoàn thành", et({"task": "giáng sinh", "status": "done", "confirm": True})[0] == 200 and one()["status"] == "done" and one()["completed_at"])
    check("sửa task: tên không có, trạng thái lạ, không có thay đổi bị từ chối", [et(x)[0] for x in ({"task": "zzz", "status": "done"}, {**ch, "status": "blocked"}, {"task": "giáng sinh"})] == [400] * 3)
    check("sửa task: khoá khác bị từ chối", et(ch, "khoa-bao-cao-thu-nghiem-0123456789")[0] == 401)

    print("Tạo / sửa qua khoá ghi (không xoá)")
    def er(body, key="khoa-ghi-thu-chi-thu-nghiem-0123456789", path="ext/record", method="POST"):
        rq = urllib.request.Request(B + path, method=method, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
        try:
            r = urllib.request.urlopen(rq); return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")
    names = lambda t, k="name": [x[k] for x in adm("GET", t)[1]]
    mk = {"type": "client", "fields": {"name": "Khách Qua Bot", "stage": "won"}}
    check("tạo khách: chưa xác nhận thì chưa ghi", er(mk)[1].get("saved") is False and "Khách Qua Bot" not in names("clients"))
    check("tạo khách: xác nhận thì ghi, trùng tên bị từ chối", er({**mk, "confirm": True})[0] == 201 and "Khách Qua Bot" in names("clients") and er({**mk, "confirm": True})[0] == 409)
    who = next(u["name"] for u in adm("GET", "users")[1] if u["active"])
    pf = {"name": "Dự án Qua Bot", "client": "qua bot", "pm": who, "budget": 4_000_000, "start_date": "2026-12-01", "end_date": "2026-12-31",
          "duration_type": "short", "scope": "Quay một video giới thiệu và chụp ảnh sự kiện"}
    made = er({"type": "project", "fields": pf, "confirm": True})
    check("tạo dự án đủ thông tin", made[0] == 201, str(made))
    check("giảm giá trị hợp đồng bị chặn (tránh mất khoản thu)", er({"type": "project", "name": "Dự án Qua Bot", "fields": {"budget": 1_000_000}, "confirm": True})[0] == 400)
    t1 = er({"type": "task", "fields": {"project": "Dự án Qua Bot", "title": "Task qua bot", "assignee": who, "due_date": "2026-12-30"}, "confirm": True})
    check("tạo task và giao người", t1[0] == 201 and t1[1]["assignee_id"], str(t1))
    t2 = er({"type": "task", "name": "task qua bot", "fields": {"title": "Task đã đổi tên"}, "confirm": True})
    check("đổi tên task", t2[0] == 200 and t2[1]["title"] == "Task đã đổi tên", str(t2))
    mv = {"type": "due", "name": "Dự án Qua Bot", "fields": {"due_date": "2027-01-10"}}
    fdue = lambda: [(r["due_date"], r["status"], r["amount"]) for r in adm("GET", "finance")[1] if r["project_id"] == made[1]["id"]]
    before = fdue()
    check("dời hạn thu: chưa xác nhận thì không ghi", er(mv)[1]["saved"] is False and fdue() == before)
    check("dời hạn thu: chỉ đổi hạn", er({**mv, "confirm": True})[0] == 200 and fdue() == [("2027-01-10", "planned", 4_000_000)], str(fdue()))
    check("dời hạn thu: thiếu hạn hoặc sai ngày bị từ chối", er({**mv, "fields": {}})[0] == 400 and er({**mv, "fields": {"due_date": "10/01"}})[0] == 400)
    lt = er({"project": "Dự án Qua Bot"}, path="ext/tasks")
    check("liệt kê task theo dự án", lt[0] == 200 and "Task đã đổi tên" in [x["title"] for x in lt[1]["tasks"]], str(lt))
    check("liệt kê task: dự án không có thì báo lỗi, sai khoá bị từ chối", er({"project": "khong-co"}, path="ext/tasks")[0] == 400 and er({"project": "Dự án Qua Bot"}, path="ext/tasks", key="sai")[0] == 401)
    ev = lambda: [e for e in adm("GET", "events")[1] if e["src"] == "fin:income:2027-01-10"]
    check("khoản thu dự kiến tự có lịch đúng hạn", len(ev()) == 1 and ev()[0]["start_at"] == "2027-01-10T09:00" and not ev()[0]["done"] and "Dự án Qua Bot" in ev()[0]["note"], str(ev()))
    check("đồng bộ lại không nhân đôi lịch", len(ev()) == 1)
    def raw(path, data, key="khoa-ghi-thu-chi-thu-nghiem-0123456789"):
        rq = urllib.request.Request(B + path, method="POST", data=data, headers={"Content-Type": "application/octet-stream", "Authorization": "Bearer " + key})
        try:
            r = urllib.request.urlopen(rq); return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")
    adm("POST", "clients", {"name": "Khách Đính File"})
    cid = next(x["id"] for x in adm("GET", "clients")[1] if x["name"] == "Khách Đính File")
    q = "ext/client-file?client=" + urllib.parse.quote("Khách Đính File") + "&name=bao-gia.pdf"
    up = raw(q, b"%PDF-1.4 bg")
    check("đính file vào khách hàng", up[0] == 201 and [f["filename"] for f in adm("GET", f"files?client_id={cid}")[1]] == ["bao-gia.pdf"], str(up))
    check("đính file: đuôi nguy hiểm và sai khoá bị từ chối", raw(q.replace(".pdf", ".exe"), b"MZ")[0] == 400 and raw(q, b"x", key="sai")[0] == 401)
    check("nhân viên không xem được file khách hàng", st("GET", f"files?client_id={cid}")[0] in (401, 403) and st("GET", f"files/{up[1]['id']}")[0] in (401, 404))
    check("xoá khách thì file đi theo", adm("DELETE", f"clients/{cid}")[0] == 200 and adm("GET", f"files/{up[1]['id']}")[0] == 404)
    pp = {"type": "paid", "name": "Dự án Qua Bot", "fields": {"paid_amount": 1_000_000}}
    mine = lambda: sorted((r["status"], r["amount"], r["due_date"]) for r in adm("GET", "finance")[1] if r["project_id"] == made[1]["id"])
    check("trả một phần: chưa xác nhận thì không ghi", er(pp)[1]["saved"] is False and mine() == [("planned", 4_000_000, "2027-01-10")])
    check("trả một phần: số tiền không hợp lệ bị từ chối", all(er({**pp, "fields": {"paid_amount": x}, "confirm": True})[0] == 400 for x in (0, 4_000_000, 9_000_000)))
    check("trả một phần: tách phần đã thu và phần còn chờ", er({**pp, "confirm": True})[0] == 200 and mine() == [("paid", 1_000_000, "2027-01-10"), ("planned", 3_000_000, "2027-01-10")], str(mine()))
    adm("PATCH", f"finance/{next(r['id'] for r in adm('GET', 'finance')[1] if r['project_id'] == made[1]['id'] and r['status'] == 'planned')}", {"amount": 4_000_000})
    adm("DELETE", f"finance/{next(r['id'] for r in adm('GET', 'finance')[1] if r['project_id'] == made[1]['id'] and r['status'] == 'paid')}")
    paid = er({"type": "paid", "name": "Dự án Qua Bot", "fields": {}, "confirm": True})
    check("đánh dấu đã thu khoản đang chờ", paid[0] == 200 and paid[1]["status"] == "paid" and paid[1]["amount"] == 4_000_000, str(paid))
    check("thu xong thì lịch tự đóng", [e["done"] for e in ev()] == [1], str(ev()))
    check("trường ngoài danh sách bị từ chối (lương, phân quyền)", er({"type": "task", "name": "Task đã đổi tên", "fields": {"approval": "approved"}})[0] == 400
          and er({"type": "users", "fields": {}})[0] == 400)
    check("không có đường xoá", er({}, method="DELETE")[0] >= 400 and er({}, path=f"tasks/{t1[1]['id']}", method="DELETE")[0] == 401 and "Task đã đổi tên" in names("tasks", "title"))
    check("khoá khác bị từ chối", er(mk, "khoa-bao-cao-thu-nghiem-0123456789")[0] == 401)

    print("Duyệt kết quả qua khoá ghi")
    sid = st("GET", "me")[1]["user"]["id"]
    st("POST", "login", {"email": "Lan@x.vn", "password": "matkhau123"})
    wait = [st("POST", "tasks", {"project_id": pj_f["id"], "title": f"Chờ duyệt {i}"})[1] for i in (1, 2)]
    for t in wait:
        st("PATCH", f"tasks/{t['id']}", {"status": "done", "link": "https://example.com/a"})
    ap = lambda body, **kw: er(body, path="ext/approve", **kw)
    seen = ap({})[1]["pending"]
    state = lambda i: next(x["done_review"] for x in adm("GET", "tasks")[1] if x["id"] == i)
    check("liệt kê task chờ duyệt, chưa duyệt gì", {t["id"] for t in wait} <= {x["id"] for x in seen} and state(wait[0]["id"]) == "pending", str(seen))
    check("xác nhận mà không nêu id bị từ chối", ap({"confirm": True})[0] == 400)
    check("một id sai thì không duyệt cái nào", ap({"confirm": True, "ids": [wait[0]["id"], 999999]})[0] == 404 and state(wait[0]["id"]) == "pending")
    check("chỉ duyệt đúng id đã nêu", ap({"confirm": True, "ids": [wait[0]["id"]]})[0] == 200 and state(wait[0]["id"]) == "approved" and state(wait[1]["id"]) == "pending")
    check("khoá khác không duyệt được", ap({}, key="khoa-bao-cao-thu-nghiem-0123456789")[0] == 401)

    print("Sự kiện: đánh dấu hoàn thành")
    ev = adm("POST", "events", {"title": "Họp xong", "start_at": iso(today) + "T10:00", "remind_min": 15})[1]
    check("sự kiện mới chưa hoàn thành", ev.get("done") == 0)
    ev2 = adm("PATCH", f"events/{ev['id']}", {"done": 1, "_ver": ev["updated_at"]})
    check("đánh dấu hoàn thành", ev2[0] == 200 and ev2[1]["done"] == 1 and any(x["id"] == ev["id"] and x["done"] == 1 for x in adm("GET", "events")[1]))
    check("mở lại sự kiện", adm("PATCH", f"events/{ev['id']}", {"done": 0, "_ver": ev2[1]["updated_at"]})[1]["done"] == 0)
    check("nhân viên không đánh dấu được sự kiện", st("PATCH", f"events/{ev['id']}", {"done": 1})[0] == 403)
    adm("DELETE", f"events/{ev['id']}")

    print("Thông báo đẩy trên thiết bị (Web Push)")
    import base64, threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    b64d = lambda x: base64.urlsafe_b64decode(x + "=" * (-len(x) % 4))
    b64e = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=").decode()
    got = []

    class Sink(BaseHTTPRequestHandler):
        def do_POST(self):
            got.append((self.path, dict(self.headers), self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(404 if self.path == "/gone" else 201); self.end_headers()
        def log_message(self, *a): pass
    sink = HTTPServer(("127.0.0.1", 0), Sink); threading.Thread(target=sink.serve_forever, daemon=True).start()
    base_ep = f"http://127.0.0.1:{sink.server_port}"
    ua = ec.generate_private_key(ec.SECP256R1()); ua_pub = ua.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    auth = os.urandom(16)
    sub = {"endpoint": base_ep + "/send", "keys": {"p256dh": b64e(ua_pub), "auth": b64e(auth)}}
    kr = adm("GET", "director/push/key")
    check("khoá VAPID công khai là điểm P-256 65 byte", kr[0] == 200 and len(b64d(kr[1]["public_key"])) == 65)
    check("khoá VAPID giữ nguyên giữa các lần gọi", adm("GET", "director/push/key")[1]["public_key"] == kr[1]["public_key"])
    check("nhân viên không đăng ký thông báo của Giám đốc", st("POST", "director/push/subscribe", sub)[0] == 403)
    check("đăng ký thiếu khoá bị từ chối", adm("POST", "director/push/subscribe", {"endpoint": sub["endpoint"], "keys": {"p256dh": "abc", "auth": "x"}})[0] == 400)
    check("endpoint không phải URL bị từ chối", adm("POST", "director/push/subscribe", {**sub, "endpoint": "ftp://x/y"})[0] == 400)
    check("gửi thử khi chưa có thiết bị báo 400", adm("POST", "director/push/test")[0] == 400)
    check("đăng ký thiết bị", adm("POST", "director/push/subscribe", sub)[1].get("devices") == 1 and adm("GET", "director/info")[1]["push_devices"] == 1)
    check("đăng ký lại cùng thiết bị không nhân đôi", adm("POST", "director/push/subscribe", sub)[1].get("devices") == 1)
    check("gửi thử thành công", adm("POST", "director/push/test")[0] == 200 and len(got) == 1)
    path, hdr, body = got[0]
    hdr = {k.lower(): v for k, v in hdr.items()}
    check("header Web Push đủ (aes128gcm, TTL, VAPID)", hdr.get("content-encoding") == "aes128gcm" and hdr.get("ttl") and hdr.get("authorization", "").startswith("vapid t="))
    jwt = hdr["authorization"][len("vapid t="):].split(", k=")[0]; h64, c64, s64 = jwt.split(".")
    pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), b64d(kr[1]["public_key"]))
    sig = b64d(s64)
    try:
        pub.verify(encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big")), (h64 + "." + c64).encode(), ec.ECDSA(hashes.SHA256())); sig_ok = True
    except Exception:
        sig_ok = False
    claims = json.loads(b64d(c64))
    check("chữ ký VAPID hợp lệ, aud đúng, còn hạn", sig_ok and claims["aud"] == base_ep and claims["exp"] > time.time() and hdr["authorization"].endswith("k=" + kr[1]["public_key"]))
    salt, rs, idlen = body[:16], int.from_bytes(body[16:20], "big"), body[20]
    eph_pub, ct = body[21:21 + idlen], body[21 + idlen:]
    secret = ua.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), eph_pub))
    ikm = HKDF(hashes.SHA256(), 32, auth, b"WebPush: info\0" + ua_pub + eph_pub).derive(secret)
    cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\0").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\0").derive(ikm)
    plain = AESGCM(cek).decrypt(nonce, ct, None)
    check("thiết bị giải mã được nội dung thông báo", rs == 4096 and plain.endswith(b"\x02") and json.loads(plain[:-1])["title"] == "Inner Agency")
    check("trang phục vụ service worker và manifest", client(B.replace("/api/", ""))("GET", "/sw.js")[0] == 200 and client(B.replace("/api/", ""))("GET", "/manifest.webmanifest")[1]["display"] == "standalone")
    check("tắt thông báo trên thiết bị", adm("DELETE", "director/push", {"endpoint": sub["endpoint"]})[1].get("devices") == 0)
    adm("POST", "director/push/subscribe", {**sub, "endpoint": base_ep + "/gone"})
    check("thiết bị đã bị thu hồi (404) tự bị xoá khi gửi", adm("POST", "director/push/test")[0] == 502 and adm("GET", "director/info")[1]["push_devices"] == 0)
    flush = lambda: subprocess.run([sys.executable, "-c", "import server; server.flush_pushes()"], cwd=ROOT, env=env, capture_output=True, text=True)
    flush()  # xả các thông báo cũ trước khi đếm
    check("PM tự bật được thông báo thiết bị; nhân viên thì không", pm2("POST", "director/push/subscribe", {**sub, "endpoint": base_ep + "/pm"})[1].get("devices") == 1
          and pm2("GET", "director/push/info")[1]["push_devices"] == 1 and st("GET", "director/push/info")[0] == 403)
    check("PM vẫn không xem được mục riêng của Giám đốc", pm2("GET", "director/info")[0] == 403)
    _, pp3, _ = proj(adm, name="Dự án báo về điện thoại", pm_id=3)
    tk = adm("POST", "tasks", {"project_id": pp3["id"], "title": "Việc cần duyệt", "assignee_id": 4})[1]
    sent = lambda: len([g for g in got if g[0] == "/pm"])
    st("PATCH", f"tasks/{tk['id']}", {"status": "done", "link": "https://docs.google.com/document/d/abc"})
    r1 = flush()
    check("nhân viên báo xong: đẩy về thiết bị của PM dự án", sent() == 1, r1.stderr[-300:])
    flush()
    check("không đẩy trùng", sent() == 1)
    adm("DELETE", f"projects/{pp3['id']}")
    pm2("DELETE", "director/push", {"endpoint": base_ep + "/pm"})
    sink.shutdown()

    print("Bảo mật và độ bền")
    r = adm("GET", "me")
    check("có header bảo mật", r[2]["X-Frame-Options"] == "DENY" and r[2]["X-Content-Type-Options"] == "nosniff")
    codes = [client(B)("POST", "login", {"email": "Lan@x.vn", "password": "sai" + str(i)})[0] for i in range(10)]
    check("giới hạn đăng nhập sai (429 sau 8 lần)", codes[:8] == [401] * 8 and codes[8:] == [429, 429], str(codes))
    check("đổi mật khẩu: sai mật khẩu cũ bị từ chối", adm("POST", "me/password", {"old": "sai", "new": "matkhaumoi1"})[0] == 403)
    check("đổi mật khẩu đúng", adm("POST", "me/password", {"old": "matkhau123", "new": "matkhaumoi1"})[0] == 200)
    _, pj, _ = proj(adm, name="Khoá")
    adm("PATCH", f"projects/{pj['id']}", {"name": "Khoá 2", "_ver": pj["updated_at"]})
    check("sửa trên bản cũ bị báo xung đột 409", adm("PATCH", f"projects/{pj['id']}", {"name": "Khoá 3", "_ver": pj["updated_at"]})[0] == 409)
    check("id số quá lớn trả 404, không lỗi 500", adm("PATCH", "tasks/99999999999999999999", {})[0] == 404)
    check("JSON hỏng trả 400", adm("POST", "tasks", raw=b"{bad")[0] == 400)
    check("xoá dự án xoá task nhưng giữ sổ thu đã nhận", adm("DELETE", f"projects/{p1['id']}")[0] == 200 and any(r["status"] == "paid" for r in adm("GET", "finance")[1] if r["source"] == "contract"))

    print("Thương hiệu (tên, logo) và hồ sơ")
    PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    anon = client(B)
    check("trang đăng nhập đọc được tên ứng dụng (công khai)", anon("GET", "branding")[1] == {"name": "Inner Agency", "logo": False, "favicon": False, "ver": "0"})
    check("nhân viên không đổi được tên/logo", st("PATCH", "branding", {"name": "X"})[0] == 403 and st("POST", "branding/logo", raw=PNG)[0] == 403)
    check("tên rỗng bị từ chối", adm("PATCH", "branding", {"name": "  "})[0] == 400)
    check("admin đổi tên", adm("PATCH", "branding", {"name": "Công ty ABC"})[1]["name"] == "Công ty ABC" and anon("GET", "branding")[1]["name"] == "Công ty ABC")
    check("logo không phải ảnh bị từ chối (văn bản, SVG)", adm("POST", "branding/logo", raw=b"hello")[0] == 400 and adm("POST", "branding/logo", raw=b"<svg onload=alert(1)></svg>")[0] == 400)
    check("logo quá 2 MB bị từ chối", adm("POST", "branding/logo", raw=PNG + b"0" * (2 * 1024 * 1024 + 10))[0] == 413)
    up1 = adm("POST", "branding/logo", raw=PNG)
    check("tải logo PNG hợp lệ", up1[0] == 201 and up1[1]["logo"] is True)
    lg = anon("GET", "branding/logo")
    check("logo xem được công khai, đúng kiểu ảnh, có nosniff", lg[0] == 200 and lg[2]["Content-Type"] == "image/png" and lg[2]["X-Content-Type-Options"] == "nosniff" and lg[1].startswith(b"\x89PNG"))
    adm("POST", "branding/logo", raw=b"\xff\xd8\xff" + b"\x00" * 16)
    brand_files = [f for f in os.listdir(tmp + "/up") if f.startswith("brand-")]
    check("thay logo: chỉ giữ một file, đổi sang JPEG", len(brand_files) == 1 and brand_files[0].endswith(".jpg") and anon("GET", "branding/logo")[2]["Content-Type"] == "image/jpeg", str(brand_files))
    check("xoá logo", adm("DELETE", "branding/logo")[1]["logo"] is False and anon("GET", "branding/logo")[0] == 404 and not [f for f in os.listdir(tmp + "/up") if f.startswith("brand-")])
    check("nhân viên không đổi được favicon", st("POST", "branding/favicon", raw=PNG)[0] == 403)
    check("favicon không phải ảnh bị từ chối", adm("POST", "branding/favicon", raw=b"<svg onload=alert(1)></svg>")[0] == 400)
    fv = adm("POST", "branding/favicon", raw=PNG)
    check("admin tải favicon riêng, không ảnh hưởng logo", fv[1]["favicon"] is True and fv[1]["logo"] is False and anon("GET", "branding/favicon")[0] == 200)
    check("xoá favicon", adm("DELETE", "branding/favicon")[1]["favicon"] is False and anon("GET", "branding/favicon")[0] == 404 and not [f for f in os.listdir(tmp + "/up") if f.startswith("favicon-")])
    check("người dùng đổi được tên hiển thị của mình", st("POST", "me/profile", {"name": "Lan Nguyễn"})[1]["name"] == "Lan Nguyễn" and st("GET", "me")[1]["user"]["name"] == "Lan Nguyễn")
    check("tên hiển thị rỗng bị từ chối", st("POST", "me/profile", {"name": ""})[0] == 400)
    check("đổi được vị trí/chức danh, hiện trong /me", st("POST", "me/profile", {"name": "Lan Nguyễn", "title": "Trưởng nhóm Content"})[1]["title"] == "Trưởng nhóm Content" and st("GET", "me")[1]["user"]["title"] == "Trưởng nhóm Content")
    check("lưu tên không kèm vị trí thì giữ nguyên vị trí cũ", st("POST", "me/profile", {"name": "Lan Nguyễn"})[1]["title"] == "Trưởng nhóm Content")
    check("chưa có ảnh đại diện thì 404", st("GET", "me/avatar")[0] == 404)
    check("ảnh đại diện không phải ảnh bị từ chối", st("POST", "me/avatar", raw=b"hello")[0] == 400 and st("POST", "me/avatar", raw=b"<svg onload=alert(1)></svg>")[0] == 400)
    check("ảnh đại diện quá 2 MB bị từ chối", st("POST", "me/avatar", raw=PNG + b"0" * (2 * 1024 * 1024 + 10))[0] == 413)
    check("tải ảnh đại diện PNG hợp lệ", st("POST", "me/avatar", raw=PNG)[0] == 201 and bool(st("GET", "me")[1]["user"]["avatar"]))
    av = st("GET", "me/avatar")
    check("ảnh đại diện đúng kiểu ảnh, có nosniff", av[0] == 200 and av[2]["Content-Type"] == "image/png" and av[2]["X-Content-Type-Options"] == "nosniff")
    check("ảnh đại diện cần đăng nhập", anon("GET", "me/avatar")[0] == 401)
    st("POST", "me/avatar", raw=b"\xff\xd8\xff" + b"\x00" * 16)
    av_files = [f for f in os.listdir(tmp + "/up") if f.startswith("avatar-")]
    check("thay ảnh đại diện: chỉ giữ một file", len(av_files) == 1 and av_files[0].endswith(".jpg"), str(av_files))
    tmpc = client(B)
    tmpc("POST", "signup", {"name": "Tạm", "email": "tam@x.vn", "password": "matkhau123", "code": "c0de"})
    tid = tmpc("GET", "me")[1]["user"]["id"]
    tmpc("POST", "me/avatar", raw=PNG)
    _, tpj, _ = proj(adm, name="Dự án người bị xoá")
    _, ttask, _ = pm("POST", "tasks", {"project_id": tpj["id"], "title": "Việc của Tạm", "assignee_id": tid})
    check("nhân viên không xoá được người khác", st("DELETE", f"users/{tid}")[0] == 403)
    check("không tự xoá chính mình", adm("DELETE", "users/1")[0] == 400)
    check("không xoá được admin/Giám đốc", adm("DELETE", "users/1")[0] == 400 and adm("DELETE", "users/99999")[0] == 404)
    check("admin xoá nhân viên", adm("DELETE", f"users/{tid}")[0] == 200 and tid not in [u["id"] for u in adm("GET", "users")[1]])
    check("người bị xoá không đăng nhập được nữa", tmpc("POST", "login", {"email": "tam@x.vn", "password": "matkhau123"})[0] == 401 and tmpc("GET", "me")[1]["user"] is None)
    check("task của người bị xoá được giữ lại, bỏ người phụ trách", [t for t in adm("GET", "tasks")[1] if t["id"] == ttask["id"]][0]["assignee_id"] is None)
    check("xoá nhân viên cũng xoá file ảnh đại diện", len([f for f in os.listdir(tmp + "/up") if f.startswith(f"avatar-{tid}-")]) == 0)
    check("xoá ảnh đại diện",st("DELETE", "me/avatar")[0] == 200 and st("GET", "me/avatar")[0] == 404 and not [f for f in os.listdir(tmp + "/up") if f.startswith("avatar-")])

    print("Lọc theo kỳ (tháng, quý, năm)")
    _, pp, _ = proj(adm, name="Dự án thử kỳ", deal_status="unsure")
    F = lambda **k: adm("POST", "finance", {"project_id": pp["id"], **k})
    F(kind="income", amount=10_000_000, status="paid", entry_date="2026-01-15")
    F(kind="income", amount=20_000_000, status="paid", entry_date="2026-05-20")
    F(kind="expense", amount=5_000_000, status="paid", entry_date="2026-05-21")
    F(kind="income", amount=1_000_000, status="paid", entry_date="2026-05-31")
    F(kind="income", amount=2_000_000, status="paid", entry_date="2026-06-01")
    F(kind="income", amount=7_000_000, status="planned", due_date="2026-07-10")
    F(kind="expense", amount=3_000_000, status="planned")  # không có hạn: chỉ nằm trong "mọi thời gian"
    st("POST", "timesheets", {"project_id": pp["id"], "work_date": "2026-05-10", "hours": 4})
    st("POST", "timesheets", {"project_id": pp["id"], "work_date": "2026-01-12", "hours": 6})
    row = lambda q="": [r for r in adm("GET", "finance/summary" + q)[1]["by_project"] if r["project_id"] == pp["id"]][0]
    a = row()
    check("mọi thời gian: đủ tất cả khoản", a["income_paid"] == 33_000_000 and a["expense_planned"] == 3_000_000 and a["income_planned"] == 7_000_000 and a["labor"] > 0, str(a))
    may = row("?from=2026-05-01&to=2026-05-31")
    check("tháng 5: thu/chi đã thực hiện đúng, tính cả ngày cuối kỳ (31/5)", may["income_paid"] == 21_000_000 and may["expense_paid"] == 5_000_000, str(may))
    check("tháng 5: không lấy khoản ngày 1/6; chi phí nhân sự = 30 triệu/tháng, 4 giờ làm", abs(may["labor"] - 30_000_000) < 1 and may["hours"] == 4, str(may))
    q1 = row("?from=2026-01-01&to=2026-03-31")
    check("quý 1: chỉ khoản tháng 1; nhân sự tháng 1 tính từ ngày có dữ liệu đầu tiên (12/1) theo tỷ lệ ngày", q1["income_paid"] == 10_000_000 and abs(q1["labor"] - 30_000_000 * 20 / 31) < 1 and q1["expense_paid"] == 0, str(q1))
    q3 = row("?from=2026-07-01&to=2026-09-30")
    check("quý 3: khoản dự kiến tính theo hạn thu", q3["income_planned"] == 7_000_000 and q3["income_paid"] == 0)
    check("khoản dự kiến không có hạn không lọt vào kỳ nào", all(row(f"?from=2026-{m:02d}-01&to=2026-{m:02d}-28")["expense_planned"] == 0 for m in range(1, 13)))
    year = row("?from=2026-01-01&to=2026-12-31")
    check("cả năm 2026: thu đã nhận = tổng các tháng", year["income_paid"] == 33_000_000 and year["income_planned"] == 7_000_000)
    check("kỳ sai bị từ chối (đảo ngày, thiếu một đầu, không phải ngày)", all(adm("GET", "finance/summary" + q)[0] == 400 for q in ("?from=2026-05-31&to=2026-05-01", "?from=2026-05-01", "?from=abc&to=def")))
    check("kỳ trả về khoảng thời gian đã áp dụng", adm("GET", "finance/summary?from=2026-05-01&to=2026-05-31")[1]["period"] == {"from": "2026-05-01", "to": "2026-05-31"} and adm("GET", "finance/summary")[1]["period"] is None)
    _, tk, _ = adm("POST", "tasks", {"project_id": pp["id"], "title": "Việc xong để đếm", "assignee_id": 4})
    check("task mới chưa có thời điểm hoàn thành", tk["completed_at"] is None)
    done = adm("PATCH", f"tasks/{tk['id']}", {"status": "done"})[1]
    check("đánh dấu xong thì ghi thời điểm hoàn thành", done["completed_at"] is not None)
    wide = f"?from={iso(today - timedelta(days=1))}&to={iso(today + timedelta(days=1))}"
    ts = {r["user_id"]: r for r in adm("GET", "team/stats" + wide)[1]}
    check("thống kê nhân sự: task xong trong kỳ tính cho người được giao", ts[4]["tasks_done"] == 1 and ts[1]["tasks_done"] == 0, str(ts[4]))
    old = {r["user_id"]: r for r in adm("GET", "team/stats?from=2020-01-01&to=2020-12-31")[1]}
    check("thống kê nhân sự: kỳ trước khi có dữ liệu thì không tính chi phí", old[4]["tasks_done"] == 0 and old[4]["hours"] == 0 and old[4]["cost"] == 0)
    allst = {r["user_id"]: r for r in adm("GET", "team/stats")[1]}
    check("thống kê nhân sự: giờ làm và chi phí cố định theo tháng", allst[4]["hours"] >= 10 and allst[4]["cost"] >= 30_000_000)
    check("chỉ admin xem được thống kê nhân sự", st("GET", "team/stats")[0] == 403 and pm("GET", "team/stats")[0] in (200, 403))
    check("mở lại task thì xoá thời điểm hoàn thành", adm("PATCH", f"tasks/{tk['id']}", {"status": "doing"})[1]["completed_at"] is None)
    check("task nhân viên không xem được tài chính theo kỳ", st("GET", "finance/summary?from=2026-05-01&to=2026-05-31")[0] == 403)

    print("Tasklist: ngày bắt đầu của task")
    _, ts1, _ = adm("POST", "tasks", {"project_id": pp["id"], "title": "Có ngày bắt đầu", "assignee_id": 4, "start_date": "2026-03-01", "due_date": "2026-03-20"})
    check("task lưu được ngày bắt đầu và ngày kết thúc", ts1["start_date"] == "2026-03-01" and ts1["due_date"] == "2026-03-20")
    check("ngày bắt đầu sau ngày kết thúc bị từ chối (tạo mới và sửa)", adm("POST", "tasks", {"project_id": pp["id"], "title": "x", "start_date": "2026-04-01", "due_date": "2026-03-01"})[0] == 400 and adm("PATCH", f"tasks/{ts1['id']}", {"start_date": "2026-03-25"})[0] == 400)
    check("sửa ngày bắt đầu hợp lệ", adm("PATCH", f"tasks/{ts1['id']}", {"start_date": "2026-03-05"})[1]["start_date"] == "2026-03-05")
    check("ngày không hợp lệ bị từ chối", adm("PATCH", f"tasks/{ts1['id']}", {"start_date": "2026-13-40"})[0] == 400)
    check("nhân viên đề xuất task được ghi ngày bắt đầu", st("POST", "tasks", {"project_id": pp["id"], "title": "Đề xuất có ngày", "start_date": "2026-06-01"})[1]["start_date"] == "2026-06-01")

    print("Tasklist: loại hình công việc và đổi người thực hiện")
    types = ["content", "design", "video_shoot", "video_edit", "photo"]
    made = [adm("POST", "tasks", {"project_id": pp["id"], "title": f"Việc {t}", "task_type": t})[1] for t in types]
    check("lưu được cả 5 loại hình công việc", [m["task_type"] for m in made] == types)
    check("task không chọn loại hình thì để trống", adm("POST", "tasks", {"project_id": pp["id"], "title": "Chưa phân loại"})[1]["task_type"] == "")
    check("loại hình không hợp lệ bị từ chối", adm("POST", "tasks", {"project_id": pp["id"], "title": "x", "task_type": "khac"})[0] == 400 and adm("PATCH", f"tasks/{made[0]['id']}", {"task_type": "abc"})[0] == 400)
    check("đổi loại hình và xoá loại hình (về trống)", adm("PATCH", f"tasks/{made[0]['id']}", {"task_type": "design"})[1]["task_type"] == "design" and adm("PATCH", f"tasks/{made[0]['id']}", {"task_type": ""})[1]["task_type"] == "")
    check("gắn hạng mục scope vào task và gỡ ra", adm("PATCH", f"tasks/{made[0]['id']}", {"scope_item": "3 Sản xuất nội dung"})[1]["scope_item"] == "3 Sản xuất nội dung" and adm("PATCH", f"tasks/{made[0]['id']}", {"scope_item": ""})[1]["scope_item"] == "")
    check("đổi người thực hiện ngay trên task (và bỏ giao)", adm("PATCH", f"tasks/{made[1]['id']}", {"assignee_id": 4})[1]["assignee_id"] == 4 and adm("PATCH", f"tasks/{made[1]['id']}", {"assignee_id": None})[1]["assignee_id"] is None)
    check("nhân viên không đổi được người thực hiện của task được giao", st("PATCH", f"tasks/{ts1['id']}", {"assignee_id": 1})[1]["assignee_id"] == 4)
    mine = adm("POST", "tasks", {"project_id": pp["id"], "title": "Giao cho nhân viên", "assignee_id": 4})[1]
    got_ = st("PATCH", f"tasks/{mine['id']}", {"task_type": "photo", "priority": "high", "start_date": "2026-06-01", "due_date": "2026-06-10", "title": "đổi tên"})[1]
    check("nhân viên chọn được loại hình, ưu tiên, bắt đầu, kết thúc của việc được giao", (got_["task_type"], got_["priority"], got_["start_date"], got_["due_date"], got_["title"]) == ("photo", "high", "2026-06-01", "2026-06-10", "Giao cho nhân viên"), got_)
    check("hạn do chính nhân viên đặt thì tự sửa được", st("PATCH", f"tasks/{mine['id']}", {"due_date": "2026-07-01"})[1]["due_date"] == "2026-07-01")
    adm("PATCH", f"tasks/{mine['id']}", {"due_date": "2026-07-05"})
    check("hạn Giám đốc đã đặt thì nhân viên không tự đổi hay xoá được", st("PATCH", f"tasks/{mine['id']}", {"due_date": "2026-08-01"})[1]["due_date"] == "2026-07-05" and st("PATCH", f"tasks/{mine['id']}", {"due_date": ""})[1]["due_date"] == "2026-07-05")
    selfmade = st("POST", "tasks", {"project_id": pp["id"], "title": "Tự tạo có hạn", "due_date": "2026-06-10"})[1]
    check("nhân viên tự tạo task có hạn rồi sửa hạn được", st("PATCH", f"tasks/{selfmade['id']}", {"due_date": "2026-06-20"})[1]["due_date"] == "2026-06-20", selfmade)
    check("không tự khai người đặt hạn để mở khoá", st("PATCH", f"tasks/{mine['id']}", {"due_by": 4, "due_date": "2026-08-01"})[1]["due_date"] == "2026-07-05")
    adm("DELETE", f"tasks/{selfmade['id']}")
    adm("DELETE", f"tasks/{mine['id']}")
    check("nhân viên đề xuất task được chọn loại hình", st("POST", "tasks", {"project_id": pp["id"], "title": "Đề xuất quay phim", "task_type": "video_shoot"})[1]["task_type"] == "video_shoot")

    print("Scope of work tự sinh task")
    sp = adm("POST", "projects", {"name": "Scope tự sinh", "client_id": base["id"], "pm_id": 2, "start_date": "2026-03-01", "end_date": "2026-09-30",
                                  "duration_type": "long", "deal_status": "won", "budget": 1_000_000,
                                  "scope": "# Nội dung\n1. Viết 10 bài đăng\n\n2. Quay 2 video"})[1]
    sts = lambda: sorted((t for t in adm("GET", "tasks")[1] if t["project_id"] == sp["id"]), key=lambda t: t["id"])
    check("mỗi dòng scope thành một task đã gắn hạng mục, bỏ dòng tiêu đề và dòng trống",
          [(t["title"], t["scope_item"]) for t in sts()] == [("Viết 10 bài đăng", "1. Viết 10 bài đăng"), ("Quay 2 video", "2. Quay 2 video")], str(sts()))
    adm("DELETE", f"tasks/{sts()[0]['id']}")
    adm("PATCH", f"projects/{sp['id']}", {"scope": "# Nội dung\n1. Viết 10 bài đăng\n2. Thiết kế 5 banner\n3. Quay 2 video"})
    check("sửa scope chỉ thêm task cho dòng mới; đổi số thứ tự không nhân đôi, task đã xoá không sống lại",
          [t["title"] for t in sts()] == ["Quay 2 video", "Thiết kế 5 banner"], str(sts()))

    print("P&L theo tháng và khoản cố định")
    now_m = date.today().isoformat()[:7]
    pnl = lambda y: {x["m"]: x for x in adm("GET", f"finance/pnl?year={y}")[1]["months"]}
    late_sal = adm("POST", "finance", {"kind": "expense", "status": "planned", "amount": 5_000_000, "due_date": "2031-01-10", "exp_type": "salary", "staff_id": 4})[1]
    check("lương hạn 10/1 là giá vốn tháng 12 (xem lại theo for_month)", [r for r in adm("GET", "finance")[1] if r["id"] == late_sal["id"]][0]["for_month"] == "" and pnl(2031)["2031-01"]["cash_out"] == 5_000_000)
    sm = adm("GET", "finance/summary?from=2031-01-01&to=2031-01-31")[1]["by_project"]
    check("lương chưa trả không tính là tiền đã chi", sum(x["labor_cash"] for x in sm) == 0)
    adm("DELETE", f"finance/{late_sal['id']}")
    early = adm("POST", "finance", {"kind": "income", "status": "paid", "amount": 8_000_000, "entry_date": "2032-12-05", "due_date": "2033-01-15"})[1]
    check("doanh thu đã thu sớm tính vào tháng thu thật", pnl(2032)["2032-12"]["revenue"] == 8_000_000 and pnl(2033)["2033-01"]["revenue"] == 0)
    adm("DELETE", f"finance/{early['id']}")
    check("nhân viên không xem được P&L và khoản cố định", st("GET", "finance/pnl")[0] == 403 and st("GET", "recurring")[0] == 403)
    check("ngày trả không hợp lệ bị từ chối", adm("POST", "recurring", {"name": "x", "amount": 1, "pay_day": 40})[0] == 400)
    rc = adm("POST", "recurring", {"name": "BHXH", "amount": 2_000_000, "pay_day": 25, "month_offset": 0})[1]
    autos = lambda: [r for r in adm("GET", "finance")[1] if r["recurring_id"] == rc["id"]]
    check("khoản cố định tự tạo cho tháng này và tháng sau, không tạo trùng", len(autos()) == 2 and len(autos()) == 2 and pnl(now_m[:4])[now_m]["fixed"] == 2_000_000, str(autos()))
    adm("PATCH", f"recurring/{rc['id']}", {"amount": 3_000_000})
    check("đổi số tiền thì khoản chưa trả đổi theo", {r["amount"] for r in autos()} == {3_000_000})
    adm("DELETE", f"recurring/{rc['id']}")
    check("xoá khoản cố định thì bỏ khoản chưa trả", autos() == [])

    print("Quy trình tạo dự án")
    full = {"name": "Dự án đủ thông tin", "client_id": base["id"], "pm_id": 2, "start_date": "2026-03-01", "end_date": "2026-09-30",
            "duration_type": "long", "deal_status": "won", "budget": 60_000_000, "scope": SCOPE, "scope_types": "video_edit,content"}
    for key, label in (("client_id", "khách hàng"), ("pm_id", "PM/Account"), ("start_date", "ngày bắt đầu"), ("end_date", "ngày kết thúc"),
                       ("duration_type", "loại dự án"), ("scope", "Scope of work"), ("budget", "tổng thu")):
        body = {k: v for k, v in full.items() if k != key}
        code, res, _ = adm("POST", "projects", body)
        check(f"thiếu {label} thì không tạo được dự án", code == 400 and label in res.get("error", ""), str(res))
    check("tổng thu bằng 0 bị từ chối", adm("POST", "projects", {**full, "budget": 0})[0] == 400)
    check("timeline sai (kết thúc trước bắt đầu) bị từ chối", adm("POST", "projects", {**full, "start_date": "2026-10-01", "end_date": "2026-09-01"})[0] == 400)
    check("Scope of work quá ngắn bị từ chối", adm("POST", "projects", {**full, "scope": "làm web"})[0] == 400)
    check("loại hình trong scope không hợp lệ bị từ chối", adm("POST", "projects", {**full, "scope_types": "content,khac"})[0] == 400)
    check("loại dự án và tình trạng chốt không hợp lệ bị từ chối", adm("POST", "projects", {**full, "duration_type": "x"})[0] == 400 and adm("POST", "projects", {**full, "deal_status": "x"})[0] == 400)
    _, nw, _ = adm("POST", "projects", full)
    check("tạo dự án đủ thông tin; loại hình scope được sắp theo thứ tự chuẩn", nw["duration_type"] == "long" and nw["deal_status"] == "won" and nw["scope_types"] == "content,video_edit")
    check("PATCH không được xoá trống trường bắt buộc", all(adm("PATCH", f"projects/{nw['id']}", {k: ""})[0] == 400 for k in ("scope", "client_id", "end_date")))
    crows = lambda pid: [r for r in adm("GET", "finance")[1] if r["project_id"] == pid and r["source"] == "contract"]
    check("dự án Đã chốt: tự sinh khoản thu dự kiến theo tổng thu", len(crows(nw["id"])) == 1 and crows(nw["id"])[0]["amount"] == 60_000_000)
    _, un, _ = adm("POST", "projects", {**full, "name": "Chưa chốt", "deal_status": "waiting"})
    check("dự án chưa chốt / đợi phản hồi: chưa sinh khoản thu dự kiến", crows(un["id"]) == [])
    adm("PATCH", f"projects/{un['id']}", {"deal_status": "won"})
    check("chuyển sang Đã chốt: sinh khoản thu dự kiến", len(crows(un["id"])) == 1 and crows(un["id"])[0]["amount"] == 60_000_000)
    adm("PATCH", f"finance/{crows(un['id'])[0]['id']}", {"status": "paid", "entry_date": iso(today)})
    adm("PATCH", f"projects/{un['id']}", {"deal_status": "waiting"})
    check("rời khỏi Đã chốt: bỏ khoản dự kiến chưa thu, giữ khoản đã thu", [r["status"] for r in crows(un["id"])] == ["paid"])
    ct = adm("POST", f"files?project_id={nw['id']}&kind=contract&name=hop-dong-bi-mat.pdf", raw=b"%PDF contract")
    check("Admin đính kèm hợp đồng cho dự án", ct[0] == 201 and ct[1]["kind"] == "contract")
    check("PM đính kèm được hợp đồng", pm("POST", f"files?project_id={nw['id']}&kind=contract&name=pm.pdf", raw=b"%PDF x")[0] == 201)
    check("nhân viên không đính kèm được hợp đồng", st("POST", f"files?project_id={nw['id']}&kind=contract&name=x.pdf", raw=b"%PDF x")[0] == 403)
    check("hợp đồng không gắn được vào task", adm("POST", f"files?task_id={t['id']}&kind=contract&name=x.pdf", raw=b"%PDF x")[0] == 403)
    check("Admin thấy file hợp đồng, nhân viên không thấy trong danh sách", any(f["kind"] == "contract" for f in adm("GET", f"files?project_id={nw['id']}")[1]) and not any(f["kind"] == "contract" for f in st("GET", f"files?project_id={nw['id']}")[1]))
    check("nhân viên không tải được file hợp đồng (404)", st("GET", f"files/{ct[1]['id']}")[0] == 404 and adm("GET", f"files/{ct[1]['id']}")[0] == 200)
    ac = adm("POST", f"files?project_id={nw['id']}&kind=contract&name=nghiem-thu.pdf&doc_type=acceptance&doc_status=sent&signed_date=2026-12-20&doc_title=BBNT%201&doc_note=Dot%201", raw=b"%PDF nt")
    check("tải biên bản nghiệm thu kèm loại, trạng thái, ngày ký, ghi chú", ac[0] == 201 and ac[1]["doc_type"] == "acceptance" and ac[1]["doc_status"] == "sent" and ac[1]["signed_date"] == "2026-12-20" and ac[1]["doc_title"] == "BBNT 1")
    check("hợp đồng cũ mặc định là Hợp đồng · Đã ký", ct[1]["doc_type"] == "contract" and ct[1]["doc_status"] == "signed")
    check("loại tài liệu sai bị từ chối", adm("POST", f"files?project_id={nw['id']}&kind=contract&name=x.pdf&doc_type=bay", raw=b"%PDF x")[0] == 400)
    check("ngày ký sai bị từ chối", adm("POST", f"files?project_id={nw['id']}&kind=contract&name=x.pdf&signed_date=32-13-2026", raw=b"%PDF x")[0] == 400)
    ed = adm("PATCH", f"files/{ac[1]['id']}/doc", {"doc_status": "signed", "doc_note": "Đã ký đủ 2 bên"})
    check("sửa trạng thái và ghi chú tài liệu", ed[0] == 200 and ed[1]["doc_status"] == "signed" and ed[1]["doc_note"] == "Đã ký đủ 2 bên" and ed[1]["doc_type"] == "acceptance")
    check("nhân viên không sửa được tài liệu hợp đồng", st("PATCH", f"files/{ac[1]['id']}/doc", {"doc_status": "draft"})[0] in (403, 404))
    check("PM sửa được tài liệu hợp đồng", pm("PATCH", f"files/{ac[1]['id']}/doc", {"doc_type": "handover"})[1]["doc_type"] == "handover")
    tl = json.dumps(st("GET", f"activity?entity=project&id={nw['id']}")[1], ensure_ascii=False)
    check("dòng thời gian cho nhân viên không lộ tên file hợp đồng", "hop-dong-bi-mat" not in tl and "contract" in tl)
    check("nhân viên không thấy tổng thu của dự án", all(r["budget"] == 0 for r in st("GET", "projects")[1]) and any(r["budget"] > 0 for r in adm("GET", "projects")[1]))

    print("Tài liệu: hợp đồng, hóa đơn, biên bản nghiệm thu, đề nghị thanh toán")
    dd = json.dumps({"b_name": "Khách A", "value": 1000000})
    d1 = adm("POST", "documents", {"kind": "contract", "number": "HD-2026-001", "title": "Hợp đồng thử", "doc_date": iso(today), "project_id": nw["id"], "data": dd})
    check("Admin tạo được văn bản hợp đồng", d1[0] == 201 and d1[1]["kind"] == "contract" and d1[1]["created_by"] == 1 and json.loads(d1[1]["data"])["value"] == 1000000)
    check("PM tạo được văn bản", pm("POST", "documents", {"kind": "payment", "number": "DNTT-1", "data": "{}"})[0] == 201)
    check("nhân viên không đọc / tạo được văn bản", st("GET", "documents")[0] == 403 and st("POST", "documents", {"kind": "invoice", "number": "x", "data": "{}"})[0] == 403)
    check("loại văn bản sai bị từ chối", adm("POST", "documents", {"kind": "bay", "number": "x"})[0] == 400)
    check("dữ liệu văn bản không phải JSON bị từ chối", adm("POST", "documents", {"kind": "invoice", "number": "x", "data": "khong-phai-json"})[0] == 400 and adm("POST", "documents", {"kind": "invoice", "number": "x", "data": "[1]"})[0] == 400)
    ud = adm("PATCH", f"documents/{d1[1]['id']}", {"status": "signed", "_ver": d1[1]["updated_at"]})
    check("sửa trạng thái văn bản", ud[0] == 200 and ud[1]["status"] == "signed")
    co = adm("POST", "documents", {"kind": "company", "title": "Thông tin công ty", "data": json.dumps({"name": "Công ty thử"})})
    check("lưu được thông tin công ty (Bên A)", co[0] == 201 and any(x["kind"] == "company" for x in adm("GET", "documents")[1]))
    check("xoá văn bản", adm("DELETE", f"documents/{d1[1]['id']}")[0] == 200 and not any(x["id"] == d1[1]["id"] for x in adm("GET", "documents")[1]))

    print("Link tài liệu ngoài của task")
    lk = "https://docs.google.com/document/d/abc123/edit"
    prop = st("POST", "tasks", {"project_id": pj["id"], "title": "Đề xuất có link", "link": lk})
    check("nhân viên đề xuất task kèm link tài liệu", prop[0] == 201 and prop[1]["link"] == lk and prop[1]["approval"] == "approved", prop[1])
    check("link không phải http(s) bị từ chối", st("POST", "tasks", {"project_id": pj["id"], "title": "x", "link": "javascript:alert(1)"})[0] == 400)
    check("link có khoảng trắng bị từ chối", adm("POST", "tasks", {"project_id": pj["id"], "title": "x", "link": "https://a.com/ b"})[0] == 400)
    check("link thiếu tên miền bị từ chối", adm("POST", "tasks", {"project_id": pj["id"], "title": "x", "link": "https://"})[0] == 400)
    check("Admin/PM xem được link của task chờ duyệt", adm("GET", "tasks")[1] and any(x["id"] == prop[1]["id"] and x["link"] == lk for x in adm("GET", "tasks")[1]))
    check("nhân viên sửa được link task mình đề xuất khi chờ duyệt", st("PATCH", f"tasks/{prop[1]['id']}", {"link": "https://docs.google.com/spreadsheets/d/xyz", "_ver": prop[1]["updated_at"]})[0] == 200)
    check("PATCH link sai bị chặn", adm("PATCH", f"tasks/{prop[1]['id']}", {"link": "ftp://x.com/a"})[0] == 400)
    check("task tự tạo có link đã ở trạng thái đã duyệt", adm("GET", "tasks")[1] and any(x["id"] == prop[1]["id"] and x["approval"] == "approved" for x in adm("GET", "tasks")[1]))
    check("xoá link bằng chuỗi rỗng", adm("PATCH", f"tasks/{prop[1]['id']}", {"link": ""})[1]["link"] == "")

    print("Loại chi: chi phí khác, lãi vay, thuế")
    e1 = adm("POST", "finance", {"kind": "expense", "amount": 5_000_000, "category": "Lãi vay ngân hàng", "status": "paid", "entry_date": date.today().isoformat(), "exp_type": "interest"})
    check("tạo khoản chi lãi vay", e1[0] == 201 and e1[1]["exp_type"] == "interest", e1[1])
    e2 = adm("POST", "finance", {"kind": "expense", "amount": 3_000_000, "category": "Thuế TNDN", "status": "paid", "entry_date": date.today().isoformat(), "exp_type": "tax"})
    check("tạo khoản chi thuế", e2[0] == 201 and e2[1]["exp_type"] == "tax")
    check("khoản chi thường mặc định là chi phí khác", adm("POST", "finance", {"kind": "expense", "amount": 1000, "category": "x", "status": "paid", "entry_date": date.today().isoformat()})[1]["exp_type"] == "")
    check("loại chi sai bị từ chối", adm("POST", "finance", {"kind": "expense", "amount": 1000, "exp_type": "abc"})[0] == 400)
    check("khoản thu không được gắn lãi vay/thuế", adm("POST", "finance", {"kind": "income", "amount": 1000, "exp_type": "tax"})[0] == 400)
    check("không đổi khoản thu thành thuế qua PATCH", adm("PATCH", f"finance/{e1[1]['id']}", {"kind": "income"})[0] == 400)
    sm = adm("GET", "finance/summary")[1]
    check("summary có chi phí nhân sự theo tháng", "labor_months" in sm and isinstance(sm["labor_months"], list))
    pf = pm2("POST", "finance", {"kind": "expense", "amount": 1, "exp_type": "tax"})
    check("PM không tạo được khoản chi thuế (chỉ Admin)", pf[0] == 403, pf[:2])

    print("Chi phí nhân sự: trả lương và thưởng theo nhân viên")
    paid = {"kind": "expense", "status": "paid", "entry_date": date.today().isoformat()}
    tot = lambda: (sum(r["expense_paid"] for r in adm("GET", "finance/summary")[1]["by_project"]), adm("GET", f"finance/summary?from={date.today()}&to={date.today()}")[1])
    spent = lambda x: sum(r["expense_paid"] for r in x["by_project"])
    a0, p0 = tot()
    check("lương/thưởng thiếu tên nhân viên bị từ chối", all(adm("POST", "finance", {**paid, "amount": 1000, "exp_type": k})[0] == 400 for k in ("salary", "bonus")))
    sal = adm("POST", "finance", {**paid, "amount": 7_000_000, "exp_type": "salary", "staff_id": 4})
    a1, p1_ = tot()
    check("ghi trả lương kèm tên nhân viên", sal[0] == 201 and sal[1]["staff_id"] == 4, sal[1])
    check("trả lương không cộng vào tổng chi (mọi kỳ và theo kỳ)", a1 == a0 and spent(p1_) == spent(p0))
    check("thưởng/phụ cấp được cộng vào tổng chi", adm("POST", "finance", {**paid, "amount": 500_000, "exp_type": "bonus", "staff_id": 4})[0] == 201 and tot()[0] == a0 + 500_000)
    ch = adm("PATCH", f"finance/{sal[1]['id']}", {"exp_type": ""})
    check("đổi sang loại khác thì bỏ tên nhân viên", ch[0] == 200 and ch[1]["staff_id"] is None, ch[1])
    check("PM không xem được khoản lương", pm2("GET", "finance")[0] == 403, pm2("GET", "auth/me")[:2])

    print("Hồ sơ doanh nghiệp của khách hàng")
    kc = adm("POST", "clients", {"name": "Nhà hàng Hồ sơ", "stage": "won", "boss_name": "Nguyễn Văn Chủ", "industry": "Ăn uống (F&B)", "province": "Đà Nẵng",
                                 "address": "12 Bạch Đằng", "website": "nhahanghoso.vn", "company_size": "small", "tax_code": "0401234567"})
    check("tạo khách có chủ DN, ngành, khu vực, địa chỉ, quy mô, MST", kc[0] == 201 and kc[1]["boss_name"] == "Nguyễn Văn Chủ" and kc[1]["province"] == "Đà Nẵng" and kc[1]["company_size"] == "small", kc[1])
    check("website thiếu http tự thêm https://", kc[1]["website"] == "https://nhahanghoso.vn", kc[1].get("website"))
    check("website sai bị từ chối", adm("POST", "clients", {"name": "Web sai", "stage": "won", "website": "javascript:alert(1)"})[0] == 400)
    check("MST có chữ bị từ chối", adm("POST", "clients", {"name": "MST sai", "stage": "won", "tax_code": "04ABC"})[0] == 400)
    check("quy mô sai bị từ chối", adm("POST", "clients", {"name": "Quy mô sai", "stage": "won", "company_size": "khổng lồ"})[0] == 400)
    check("PATCH đổi ngành và tỉnh", adm("PATCH", f"clients/{kc[1]['id']}", {"industry": "Du lịch - Khách sạn - Resort", "province": "Hà Nội"})[1]["province"] == "Hà Nội")
    csvt = "Tên,Chủ doanh nghiệp,Ngành nghề,Tỉnh/thành,Địa chỉ,Website,MST\nCông ty CSV,Trần Chủ,Bất động sản,TP. Hồ Chí Minh,1 Lê Lợi,csv.vn,0312345678\n"
    imp = adm("POST", "clients/import", {"csv": csvt})
    check("nhập CSV nhận cột chủ DN, ngành, tỉnh, địa chỉ, website, MST", imp[0] == 200 and imp[1].get("added") == 1, imp[1])
    got = [x for x in adm("GET", "clients")[1] if x["name"] == "Công ty CSV"]
    check("khách nhập CSV có đủ hồ sơ", got and got[0]["boss_name"] == "Trần Chủ" and got[0]["industry"] == "Bất động sản" and got[0]["province"] == "TP. Hồ Chí Minh" and got[0]["website"] == "https://csv.vn", got)

    print("Hạng mục task cho trang Hiệu suất")
    for tt in ("content", "script", "video_edit", "retouch", "design", "ads", "video_shoot", "plan", "other"):
        r = adm("POST", "tasks", {"project_id": pj["id"], "title": f"Hạng mục {tt}", "task_type": tt})
        check(f"tạo task hạng mục {tt}", r[0] == 201 and r[1]["task_type"] == tt, r[1])
    check("hạng mục sai bị từ chối", adm("POST", "tasks", {"project_id": pj["id"], "title": "x", "task_type": "abc"})[0] == 400)
    check("task hoàn thành có completed_at để tính hiệu suất", (lambda r: r[0] == 201 and r[1]["completed_at"])(adm("POST", "tasks", {"project_id": pj["id"], "title": "Xong", "status": "done", "assignee_id": 1})))
    sc = adm("PATCH", f"projects/{pj['id']}", {"scope_types": "ads,content,plan", "_ver": adm("GET", "projects")[1][0]["updated_at"]}) if False else None

    print("Chi phí nhân sự cố định theo tháng")
    check("PATCH chi phí cố định theo tháng", adm("PATCH", "users/5", {"monthly_cost": 12_500_000})[1].get("ok") is not False and [u for u in adm("GET", "users")[1] if u["id"] == 5][0]["monthly_cost"] == 12_500_000)
    check("chi phí cố định âm bị từ chối", adm("PATCH", "users/5", {"monthly_cost": -1})[0] == 400)
    sm2 = adm("GET", "finance/summary")[1]
    check("labor_months: tháng trước khi có khoản tự tạo lấy tổng chi phí cố định, từ tháng này lấy theo sổ", sm2["labor_months"] and all(abs(x["s"] - (42_500_000 if x["m"] < date.today().isoformat()[:7] else 0)) < 1 for x in sm2["labor_months"]), sm2["labor_months"][-3:])
    fut = adm("GET", "finance/summary?from=2099-01-01&to=2099-12-31")[1]["by_project"]
    check("các tháng chưa tới không bị tính chi phí nhân sự", all(r["labor"] == 0 for r in fut))
    ld = adm("GET", "finance/summary")[1].get("labor_detail", [])
    check("summary có chi phí nhân sự chi tiết theo người và dự án", ld and all({"user_id", "project_id", "cost"} <= set(x) for x in ld) and abs(sum(x["cost"] for x in ld) - sum(r["labor"] for r in adm("GET", "finance/summary")[1]["by_project"])) < 1, ld[:2])
    adm("PATCH", "users/5", {"monthly_cost": 0})

    print("Cấp bậc và vai trò chuyên môn")
    uj = lambda uid: [u for u in adm("GET", "users")[1] if u["id"] == uid][0]
    check("nhân viên chọn vai trò chuyên môn (content creator)", adm("PATCH", "users/5", {"job_role": "content_creator"})[0] == 200 and uj(5)["job_role"] == "content_creator")
    check("nhân viên: vai trò của POD (PM) bị từ chối", adm("PATCH", "users/5", {"job_role": "pm"})[0] == 400)
    check("vai trò lạ bị từ chối", adm("PATCH", "users/5", {"job_role": "abc"})[0] == 400)
    check("POD chọn PM hoặc Account", adm("PATCH", "users/3", {"job_role": "account"})[0] == 200 and uj(3)["job_role"] == "account")
    check("POD: vai trò của nhân viên bị từ chối", adm("PATCH", "users/3", {"job_role": "designer"})[0] == 400)
    check("đổi cấp bậc thì bỏ vai trò không còn hợp lệ", adm("PATCH", "users/5", {"role": "pm"})[0] == 200 and uj(5)["job_role"] == "" and adm("PATCH", "users/5", {"role": "staff"})[0] == 200)
    check("Giám đốc không có vai trò chuyên môn", adm("PATCH", "users/1", {"job_role": "pm"})[0] == 400)
    check("nhân viên xem được vai trò chuyên môn của đồng nghiệp", "job_role" in st("GET", "users")[1][0])
    adm("PATCH", "users/3", {"job_role": ""})

    print("Thông báo, checklist, xin dời hạn, hỗ trợ, mục tiêu tháng")
    lg = st2("POST", "login", {"email": "Minh@x.vn", "password": "matkhau123"})
    check("nhân viên thứ hai đăng nhập lại để thử quyền", lg[0] == 200, lg[1])
    st("POST", "login", {"email": "Lan@x.vn", "password": "matkhau123"})
    # nhân viên st (id 4, Lan) được giao một task trong dự án do pm (PM1, id 2) phụ trách
    _, pj2, _ = proj(pm, name="Dự án nhân viên", budget=10_000_000)
    due0 = iso(today + timedelta(days=3))
    tk2 = adm("POST", "tasks", {"project_id": pj2["id"], "title": "Việc có hạn", "assignee_id": 4, "due_date": due0})[1]
    nt = st("GET", "notifications")[1]
    check("giao việc tạo thông báo cho người được giao", any(n["kind"] == "assigned" and "Việc có hạn" in n["text"] for n in nt["items"]) and nt["unread"] >= 1, str(nt)[:200])
    check("không tự nhận thông báo khi tự giao", not any("Việc có hạn" in n["text"] for n in adm("GET", "notifications")[1]["items"]))
    check("đánh dấu đã đọc từng thông báo", st("POST", "notifications/read", {"ids": [nt["items"][0]["id"]]})[0] == 200 and st("GET", "notifications")[1]["unread"] == nt["unread"] - 1)
    check("đọc tất cả", st("POST", "notifications/read", {"all": True})[0] == 200 and st("GET", "notifications")[1]["unread"] == 0)
    check("đọc thông báo thiếu tham số bị từ chối", st("POST", "notifications/read", {})[0] == 400)
    check("thông báo của người này không lộ cho người kia", all(n["id"] not in [x["id"] for x in st2("GET", "notifications")[1]["items"]] for n in nt["items"]))
    # checklist
    cl = json.dumps([{"t": "Viết nháp", "d": 1}, {"t": "Duyệt nội bộ", "d": 0}], ensure_ascii=False)
    r = st("PATCH", f"tasks/{tk2['id']}", {"checklist": cl, "_ver": tk2["updated_at"]})
    check("nhân viên được giao lưu checklist cho task", r[0] == 200 and json.loads(r[1]["checklist"]) == [{"t": "Viết nháp", "d": 1}, {"t": "Duyệt nội bộ", "d": 0}], r[1])
    check("checklist sai định dạng bị từ chối", st("PATCH", f"tasks/{tk2['id']}", {"checklist": "không phải json"})[0] == 400 and st("PATCH", f"tasks/{tk2['id']}", {"checklist": json.dumps([{"t": ""}])})[0] == 400)
    check("checklist quá 30 bước bị từ chối", adm("PATCH", f"tasks/{tk2['id']}", {"checklist": json.dumps([{"t": f"b{i}"} for i in range(31)])})[0] == 400)
    # xin dời hạn
    check("người không được giao không xin dời hạn được", st2("POST", f"tasks/{tk2['id']}/extend", {"new_date": iso(today + timedelta(days=6)), "reason": "x"})[0] == 403)
    check("xin dời hạn thiếu lý do bị từ chối", st("POST", f"tasks/{tk2['id']}/extend", {"new_date": iso(today + timedelta(days=6)), "reason": ""})[0] == 400)
    check("hạn mới không sau hạn cũ bị từ chối", st("POST", f"tasks/{tk2['id']}/extend", {"new_date": due0, "reason": "x"})[0] == 400)
    ex = st("POST", f"tasks/{tk2['id']}/extend", {"new_date": iso(today + timedelta(days=6)), "reason": "Khách chưa gửi tư liệu"})
    check("nhân viên xin dời hạn thành công", ex[0] == 201 and ex[1]["status"] == "pending", ex[1])
    check("không gửi trùng yêu cầu đang chờ", st("POST", f"tasks/{tk2['id']}/extend", {"new_date": iso(today + timedelta(days=7)), "reason": "x"})[0] == 409)
    check("PM của dự án và Giám đốc nhận thông báo xin dời hạn", any("xin dời hạn" in n["text"] for n in pm("GET", "notifications")[1]["items"]) and any("xin dời hạn" in n["text"] for n in adm("GET", "notifications")[1]["items"]))
    check("PM khác (không phụ trách) không duyệt được", pm2("POST", f"extensions/{ex[1]['id']}/approve", {})[0] == 403)
    check("nhân viên không tự duyệt", st("POST", f"extensions/{ex[1]['id']}/approve", {})[0] == 403)
    check("từ chối cần có lý do", pm("POST", f"extensions/{ex[1]['id']}/reject", {})[0] == 400)
    check("PM duyệt dời hạn: hạn task đổi", pm("POST", f"extensions/{ex[1]['id']}/approve", {})[0] == 200 and [t for t in adm("GET", "tasks")[1] if t["id"] == tk2["id"]][0]["due_date"] == iso(today + timedelta(days=6)))
    check("không duyệt hai lần", pm("POST", f"extensions/{ex[1]['id']}/approve", {})[0] == 400)
    check("nhân viên nhận thông báo kết quả dời hạn", any("đồng ý dời hạn" in n["text"] for n in st("GET", "notifications")[1]["items"]))
    check("nhân viên thấy yêu cầu của mình", [e["status"] for e in st("GET", "extensions")[1]] == ["approved"])
    ex2 = st("POST", f"tasks/{tk2['id']}/extend", {"new_date": iso(today + timedelta(days=9)), "reason": "Thêm lần nữa"})[1]
    check("PM từ chối kèm lý do", pm("POST", f"extensions/{ex2['id']}/reject", {"note": "Đã dời một lần rồi"})[0] == 200 and any("từ chối dời hạn" in n["text"] for n in st("GET", "notifications")[1]["items"]))
    # gọi hỗ trợ
    check("gọi hỗ trợ cần nội dung", st("POST", f"tasks/{tk2['id']}/help", {"message": ""})[0] == 400)
    hp = st("POST", f"tasks/{tk2['id']}/help", {"message": "Cần khách duyệt concept"})
    check("gọi hỗ trợ gửi tới PM của dự án và ghi vào bình luận", hp[0] == 201 and hp[1]["sent_to"] == [2] and any("[Cần hỗ trợ]" in c["body"] for c in adm("GET", f"comments?task_id={tk2['id']}")[1]), hp[1])
    check("PM nhận thông báo cần hỗ trợ", any(n["kind"] == "help" for n in pm("GET", "notifications")[1]["items"]))
    check("người ngoài không gọi hỗ trợ cho task của người khác", st2("POST", f"tasks/{tk2['id']}/help", {"message": "x"})[0] == 403)
    # mục tiêu tháng
    mon = today.strftime("%Y-%m")
    check("nhân viên không đặt được mục tiêu", st("PUT", "goals", {"user_id": 4, "month": mon, "tasks_target": 10, "ontime_target": 80})[0] == 403)
    check("PM đặt mục tiêu tháng cho nhân viên", pm("PUT", "goals", {"user_id": 4, "month": mon, "tasks_target": 12, "ontime_target": 85})[0] == 200)
    check("đặt lại thì cập nhật chứ không nhân đôi", pm("PUT", "goals", {"user_id": 4, "month": mon, "tasks_target": 15, "ontime_target": 90})[0] == 200 and [(g["tasks_target"], g["ontime_target"]) for g in st("GET", f"goals?month={mon}")[1]] == [(15, 90)])
    check("mục tiêu sai (tỉ lệ > 100) bị từ chối", pm("PUT", "goals", {"user_id": 4, "month": mon, "tasks_target": 5, "ontime_target": 120})[0] == 400 and pm("PUT", "goals", {"user_id": 4, "month": "abc", "tasks_target": 5, "ontime_target": 50})[0] == 400)
    check("nhân viên chỉ thấy mục tiêu của mình", st2("GET", f"goals?month={mon}")[1] == [] and len(pm("GET", f"goals?month={mon}")[1]) == 1)
    check("nhân viên nhận thông báo khi được đặt mục tiêu", any(n["kind"] == "goal" for n in st("GET", "notifications")[1]["items"]))
    check("đặt lại mục tiêu khi chưa đọc thì chỉ còn một thông báo", len([n for n in st("GET", "notifications")[1]["items"] if n["kind"] == "goal"]) == 1)

    # báo xong + duyệt kết quả
    tr = adm("POST", "tasks", {"project_id": pj["id"], "title": "Kết quả cần duyệt", "assignee_id": 4, "status": "doing", "due_date": today.isoformat()})[1]
    check("nhân viên báo xong mà chưa có link bị từ chối", st("PATCH", f"tasks/{tr['id']}", {"status": "done"})[0] == 400)
    ok = st("PATCH", f"tasks/{tr['id']}", {"status": "done", "link": "https://docs.google.com/document/d/abc"})
    check("báo xong kèm link thì chờ duyệt", ok[0] == 200 and ok[1]["done_review"] == "pending", ok)
    check("Giám đốc và PM dự án nhận thông báo kết quả", any(n["kind"] == "result" for n in pm("GET", "notifications")[1]["items"]) and any(n["kind"] == "result" for n in adm("GET", "notifications")[1]["items"]))
    check("nhân viên không tự duyệt kết quả", st("POST", f"tasks/{tr['id']}/accept", {})[0] == 403)
    check("yêu cầu sửa cần lý do", pm("POST", f"tasks/{tr['id']}/redo", {})[0] == 400)
    rd = pm("POST", f"tasks/{tr['id']}/redo", {"note": "Sai font"})
    check("yêu cầu sửa đưa task về đang làm kèm ghi chú", rd[0] == 200 and rd[1]["status"] == "doing" and rd[1]["done_review"] == "rejected" and rd[1]["review_note"] == "Sai font", rd)
    check("nhân viên nhận thông báo yêu cầu sửa", any(n["kind"] == "result" and "Sai font" in n["text"] for n in st("GET", "notifications")[1]["items"]))
    st("PATCH", f"tasks/{tr['id']}", {"status": "done"})
    ac = adm("POST", f"tasks/{tr['id']}/accept", {})
    check("Giám đốc duyệt kết quả", ac[0] == 200 and ac[1]["done_review"] == "approved" and ac[1]["status"] == "done", ac)
    check("duyệt lại task đã duyệt bị từ chối", adm("POST", f"tasks/{tr['id']}/accept", {})[0] == 400)
    tq = adm("POST", "tasks", {"project_id": pj["id"], "title": "Giám đốc tự xong", "assignee_id": 4, "status": "doing"})[1]
    check("Giám đốc đánh dấu xong thì không cần duyệt", adm("PATCH", f"tasks/{tq['id']}", {"status": "done"})[1]["done_review"] == "")

    print("Tiếp tục dự án cũ")
    _, od, _ = proj(adm, name="Dự án ký tiếp", start_date="2026-01-01", end_date="2026-01-31", budget=5_000_000)
    _, od2, _ = proj(adm, name="Dự án ký tiếp 2", start_date="2026-01-01", end_date="2026-01-31", budget=2_000_000)
    od = adm("PATCH", f"projects/{od['id']}", {"status": "done"})[1]
    orows = lambda: sorted((r for r in adm("GET", "finance")[1] if r["project_id"] == od["id"] and r["source"] == "contract"), key=lambda r: r["seq"])
    cur = lambda pid: [r for r in adm("GET", "projects")[1] if r["id"] == pid][0]
    item = lambda p, a: {"id": p["id"], "amount": a, "_ver": p["updated_at"]}
    renew = lambda c, end, *items: c("POST", "projects/renew", {"end_date": end, "items": list(items)})[0]
    check("nhân viên không tiếp tục được dự án", renew(st, "2026-02-28", item(od, 1000)) == 403)
    check("hạn mới không sau hạn cũ bị từ chối", renew(adm, "2026-01-31", item(od, 1000)) == 400)
    check("một dự án lỗi thì không dự án nào đổi", renew(adm, "2026-02-28", item(od, 1000), item(od2, 0)) == 400 and cur(od["id"])["budget"] == 5_000_000 and len(orows()) == 1)
    check("tiếp tục dự án cũ được", renew(adm, "2026-02-28", item(od, 3_000_000)) == 200)
    n = cur(od["id"])
    check("kéo hạn, cộng tổng thu, mở lại dự án", n["end_date"] == "2026-02-28" and n["budget"] == 8_000_000 and n["status"] == "active", n)
    check("thêm khoản thu mới, khoản cũ giữ nguyên hạn", [(r["amount"], r["due_date"]) for r in orows()] == [(5_000_000, "2026-01-31"), (3_000_000, "2026-02-28")], orows())
    check("bấm lại với dữ liệu cũ bị từ chối", renew(adm, "2026-03-31", item(od, 3_000_000)) == 409)

    print("Form liên hệ từ website giới thiệu")
    def lead(body, origin="https://theinnervn.com"):
        rq = urllib.request.Request(B + "public/contact", method="POST", data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **({"Origin": origin} if origin else {})})
        try:
            r = urllib.request.urlopen(rq); return r.status, dict(r.headers), json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), json.loads(e.read() or b"{}")
    ok = {"name": "Chị Lan", "email": "lan@abc.vn", "budget": "50 – 120 triệu", "message": "Cần làm nhận diện cho quán cà phê"}
    n0 = len(adm("GET", "clients")[1])
    r1 = lead(ok)
    check("form liên hệ: gửi từ trang web hợp lệ được nhận kèm CORS", r1[0] == 200 and r1[1].get("Access-Control-Allow-Origin") == "https://theinnervn.com")
    cl = adm("GET", "clients")[1]
    check("form liên hệ: tạo khách tiềm năng nguồn Website", len(cl) == n0 + 1 and any(x["name"] == "Chị Lan" and x["stage"] == "prospect" and x["source"] == "Website" for x in cl))
    check("form liên hệ: từ trang lạ hoặc không có Origin bị từ chối", lead(ok, "https://trang-la.com")[0] == 403 and lead(ok, None)[0] == 403)
    check("form liên hệ: thiếu thông tin hoặc email sai bị từ chối", lead({**ok, "email": "abc"})[0] == 400 and lead({**ok, "message": ""})[0] == 400)
    check("form liên hệ: ô bẫy bot được điền thì không tạo khách", lead({**ok, "name": "Bot", "website": "http://spam"})[0] == 200 and len(adm("GET", "clients")[1]) == n0 + 1)

    print("Sao lưu")
    adm("POST", f"files?project_id={pj['id']}&name=brief.pdf", raw=b"%PDF backup")
    out = subprocess.run([sys.executable, "server.py", "--backup", tmp + "/bk"], cwd=ROOT, env=env, capture_output=True, text=True)
    zips = sorted(Path(tmp + "/bk").glob("*.zip"))
    check("lệnh sao lưu tạo file zip", out.returncode == 0 and len(zips) == 1)
    if zips:
        z = zipfile.ZipFile(zips[0]); z.extract("data.db", tmp + "/restore")
        c = sqlite3.connect(tmp + "/restore/data.db")
        check("khôi phục: CSDL nguyên vẹn và có dữ liệu", c.execute("pragma integrity_check").fetchone()[0] == "ok" and c.execute("select count(*) from tasks").fetchone()[0] > 0)
        check("sao lưu gồm file đính kèm", any(n.startswith("uploads/") for n in z.namelist()))


if __name__ == "__main__":
    main()
