#!/usr/bin/env python3
"""Phần mềm quản lý dự án cho agency (nội bộ, 7-10 người). Chỉ dùng thư viện chuẩn Python 3.

Chạy:  python3 server.py
Biến môi trường (tuỳ chọn):
  PORT=8000  HOST=127.0.0.1 (đặt 0.0.0.0 để cả công ty trong mạng LAN truy cập)
  TEAM_CODE=...  mã mời để đăng ký (mặc định tự sinh, in ra khi khởi động)
  MAX_USERS=12  MAX_FILE_MB=20  UPLOAD_DIR=uploads
  TELEGRAM_BOT_TOKEN=...  token bot từ @BotFather để gửi nhắc sáng/tối cho Giám đốc
  MORNING_AT=08:00  EVENING_AT=18:00  (giờ Việt Nam, đổi được trong mục Hôm nay)

Vai trò: admin (toàn quyền + tài chính + nhân sự), pm (khách hàng, dự án, task),
staff (xem, cập nhật task được giao, ghi giờ làm). Người đăng ký đầu tiên là admin.
"""
import sys, base64, contextlib, csv, hashlib, hmac, html, io, json, math, os, re, secrets, sqlite3, threading, time, unicodedata, urllib.error, urllib.request
from datetime import date, datetime, timedelta, timezone, time as dtime
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

ROOT = Path(__file__).parent
DB_PATH = Path(os.environ.get("DB_PATH", ROOT / "data.db"))
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8000"))
MAX_USERS = int(os.environ.get("MAX_USERS", "12"))
SESSION_DAYS = 14
CAL_KEY = os.environ.get("CALENDAR_API_KEY", "")  # khoá chỉ có quyền thêm lịch cho Giám đốc (tắt nếu ngắn hơn 24 ký tự)
FIN_KEY = os.environ.get("FINANCE_ADD_KEY", "")  # khoá chỉ được THÊM khoản thu/chi, không sửa/xoá (tắt nếu ngắn hơn 24 ký tự)
REPORT_KEY = os.environ.get("REPORT_API_KEY", "")  # khoá chỉ ĐỌC số liệu tổng hợp để làm báo cáo (tắt nếu ngắn hơn 24 ký tự)
COOKIE_SECURE = bool(os.environ.get("COOKIE_SECURE"))  # đặt khi chạy sau HTTPS
TRUST_PROXY = bool(os.environ.get("TRUST_PROXY"))      # tin X-Forwarded-For khi đứng sau reverse proxy
FAILS = {}  # giới hạn đăng nhập sai: khoá -> danh sách thời điểm
# các trang web công khai được phép gửi form liên hệ về app (CORS); thêm bằng biến môi trường SITE_ORIGINS, cách nhau dấu phẩy
SITE_ORIGINS = {o.strip().rstrip("/") for o in os.environ.get(
    "SITE_ORIGINS", "https://theinnervn.com,https://www.theinnervn.com,https://the-inner.vercel.app").split(",") if o.strip()}
UPLOADS = Path(os.environ.get("UPLOAD_DIR", ROOT / "uploads"))
MAX_FILE = int(os.environ.get("MAX_FILE_MB", "20")) * 1024 * 1024
ALLOWED_EXT = {"pdf", "png", "jpg", "jpeg", "gif", "webp", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "md",
               "csv", "zip", "rar", "psd", "ai", "fig", "mp4", "mov", "mp3"}
ROLES = ("admin", "pm", "staff")


@contextlib.contextmanager
def db():
    c = sqlite3.connect(DB_PATH, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()


def init_db():
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
          salt BLOB NOT NULL, pw BLOB NOT NULL, role TEXT NOT NULL DEFAULT 'staff',
          hourly_cost REAL NOT NULL DEFAULT 0, monthly_cost REAL NOT NULL DEFAULT 0, job_role TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1,
          is_director INTEGER NOT NULL DEFAULT 0, telegram_chat_id TEXT);
        CREATE TABLE IF NOT EXISTS sessions(
          token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE IF NOT EXISTS clients(
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, contact TEXT NOT NULL DEFAULT '',
          email TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
          stage TEXT NOT NULL DEFAULT 'prospect', wait_reason TEXT NOT NULL DEFAULT '',
          lost_reason TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '',
          need TEXT NOT NULL DEFAULT '', expected_value REAL NOT NULL DEFAULT 0,
          win_prob REAL NOT NULL DEFAULT 0, owner_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
          next_contact TEXT NOT NULL DEFAULT '',
          boss_name TEXT NOT NULL DEFAULT '', industry TEXT NOT NULL DEFAULT '', province TEXT NOT NULL DEFAULT '',
          address TEXT NOT NULL DEFAULT '', website TEXT NOT NULL DEFAULT '', company_size TEXT NOT NULL DEFAULT '',
          tax_code TEXT NOT NULL DEFAULT '',
          created_at REAL NOT NULL, updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS notifications(
          id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          kind TEXT NOT NULL DEFAULT '', text TEXT NOT NULL, link TEXT NOT NULL DEFAULT '',
          is_read INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_notif_user ON notifications(user_id, is_read, id);
        CREATE TABLE IF NOT EXISTS extensions(
          id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
          user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          old_date TEXT NOT NULL DEFAULT '', new_date TEXT NOT NULL, reason TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'pending', decided_by INTEGER, decision_note TEXT NOT NULL DEFAULT '',
          created_at REAL NOT NULL, decided_at REAL);
        CREATE TABLE IF NOT EXISTS goals(
          id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          month TEXT NOT NULL, tasks_target INTEGER NOT NULL DEFAULT 0, ontime_target INTEGER NOT NULL DEFAULT 0,
          UNIQUE(user_id, month));
        CREATE TABLE IF NOT EXISTS client_contacts(
          id INTEGER PRIMARY KEY, client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
          user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
          contact_date TEXT NOT NULL, channel TEXT NOT NULL DEFAULT 'call', content TEXT NOT NULL,
          created_at REAL NOT NULL, updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS documents(
          id INTEGER PRIMARY KEY, kind TEXT NOT NULL DEFAULT 'contract', number TEXT NOT NULL DEFAULT '',
          title TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'draft', doc_date TEXT NOT NULL DEFAULT '',
          project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL, client_id INTEGER REFERENCES clients(id) ON DELETE SET NULL,
          data TEXT NOT NULL DEFAULT '{}', created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
          created_at REAL NOT NULL, updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS projects(
          id INTEGER PRIMARY KEY, name TEXT NOT NULL,
          client_id INTEGER REFERENCES clients(id) ON DELETE SET NULL,
          pm_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
          status TEXT NOT NULL DEFAULT 'active', budget REAL NOT NULL DEFAULT 0,
          start_date TEXT NOT NULL DEFAULT '', end_date TEXT NOT NULL DEFAULT '',
          description TEXT NOT NULL DEFAULT '', duration_type TEXT NOT NULL DEFAULT '',
          deal_status TEXT NOT NULL DEFAULT 'won', scope TEXT NOT NULL DEFAULT '', scope_types TEXT NOT NULL DEFAULT '',
          created_at REAL NOT NULL, updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS tasks(
          id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
          title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
          assignee_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
          status TEXT NOT NULL DEFAULT 'todo', priority TEXT NOT NULL DEFAULT 'normal',
          due_date TEXT NOT NULL DEFAULT '', start_date TEXT NOT NULL DEFAULT '',
          task_type TEXT NOT NULL DEFAULT '', scope_item TEXT NOT NULL DEFAULT '',
          blocked_reason TEXT NOT NULL DEFAULT '', blocked_since REAL,
          created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
          approval TEXT NOT NULL DEFAULT 'approved', approved_by INTEGER, reject_reason TEXT NOT NULL DEFAULT '',
          completed_at REAL, link TEXT NOT NULL DEFAULT '', checklist TEXT NOT NULL DEFAULT '[]',
          done_review TEXT NOT NULL DEFAULT '', review_note TEXT NOT NULL DEFAULT '',
          created_at REAL NOT NULL, updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS comments(
          id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
          user_id INTEGER REFERENCES users(id) ON DELETE SET NULL, body TEXT NOT NULL,
          mentions TEXT NOT NULL DEFAULT '[]', created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS attachments(
          id INTEGER PRIMARY KEY, task_id INTEGER REFERENCES tasks(id) ON DELETE CASCADE,
          project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE, filename TEXT NOT NULL,
          stored TEXT NOT NULL, size INTEGER NOT NULL, user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
          created_at REAL NOT NULL, kind TEXT NOT NULL DEFAULT 'file');
        CREATE TABLE IF NOT EXISTS activity(
          id INTEGER PRIMARY KEY, entity TEXT NOT NULL, entity_id INTEGER NOT NULL, project_id INTEGER,
          user_id INTEGER, action TEXT NOT NULL, label TEXT NOT NULL DEFAULT '', detail TEXT NOT NULL DEFAULT '{}',
          created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS events(
          id INTEGER PRIMARY KEY, owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          title TEXT NOT NULL, start_at TEXT NOT NULL, end_at TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
          remind_min INTEGER NOT NULL DEFAULT 0, reminded INTEGER NOT NULL DEFAULT 0, done INTEGER NOT NULL DEFAULT 0,
          created_at REAL NOT NULL, updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS digests(
          id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          kind TEXT NOT NULL, day TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', content TEXT NOT NULL DEFAULT '',
          attempts INTEGER NOT NULL DEFAULT 0, last_attempt REAL, last_error TEXT NOT NULL DEFAULT '',
          sent_at REAL, created_at REAL NOT NULL, UNIQUE(user_id, kind, day));
        CREATE TABLE IF NOT EXISTS push_subs(
          id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          endpoint TEXT NOT NULL UNIQUE, p256dh TEXT NOT NULL, auth TEXT NOT NULL, created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS tg_links(
          code TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS act_entity ON activity(entity, entity_id);
        CREATE INDEX IF NOT EXISTS act_project ON activity(project_id);
        CREATE TABLE IF NOT EXISTS timesheets(
          id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
          task_id INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
          work_date TEXT NOT NULL, hours REAL NOT NULL, note TEXT NOT NULL DEFAULT '',
          created_at REAL NOT NULL, updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS finance(
          id INTEGER PRIMARY KEY, project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
          kind TEXT NOT NULL, category TEXT NOT NULL DEFAULT '', amount REAL NOT NULL,
          entry_date TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'planned',
          note TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'manual', due_date TEXT NOT NULL DEFAULT '',
          seq INTEGER NOT NULL DEFAULT 0, exp_type TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS project_closings(
          project_id INTEGER PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE, closed_at REAL NOT NULL,
          budget REAL NOT NULL, income_paid REAL NOT NULL, income_planned REAL NOT NULL,
          expense_paid REAL NOT NULL, expense_planned REAL NOT NULL, labor REAL NOT NULL, hours REAL NOT NULL);
        """)


    # Nâng cấp CSDL cũ (trước khi có pipeline): khách cũ coi như "đã chốt".
    with db() as c:
        have = {r["name"] for r in c.execute("PRAGMA table_info(clients)")}
        for col, ddl in (("stage", "TEXT NOT NULL DEFAULT 'won'"), ("wait_reason", "TEXT NOT NULL DEFAULT ''"),
                         ("lost_reason", "TEXT NOT NULL DEFAULT ''"), ("source", "TEXT NOT NULL DEFAULT ''"),
                         ("need", "TEXT NOT NULL DEFAULT ''"), ("expected_value", "REAL NOT NULL DEFAULT 0"),
                         ("win_prob", "REAL NOT NULL DEFAULT 0"),
                         ("owner_id", "INTEGER REFERENCES users(id) ON DELETE SET NULL"),
                         ("next_contact", "TEXT NOT NULL DEFAULT ''"),
                         ("boss_name", "TEXT NOT NULL DEFAULT ''"), ("industry", "TEXT NOT NULL DEFAULT ''"),
                         ("province", "TEXT NOT NULL DEFAULT ''"), ("address", "TEXT NOT NULL DEFAULT ''"),
                         ("website", "TEXT NOT NULL DEFAULT ''"), ("company_size", "TEXT NOT NULL DEFAULT ''"),
                         ("tax_code", "TEXT NOT NULL DEFAULT ''")):
            if col not in have:
                c.execute(f"ALTER TABLE clients ADD COLUMN {col} {ddl}")
        if "exp_type" not in {r["name"] for r in c.execute("PRAGMA table_info(finance)")}:
            c.execute("ALTER TABLE finance ADD COLUMN exp_type TEXT NOT NULL DEFAULT ''")  # '' = chi phí khác; interest = lãi vay; tax = thuế
        if "staff_id" not in {r["name"] for r in c.execute("PRAGMA table_info(finance)")}:  # nhân viên nhận lương / thưởng
            c.execute("ALTER TABLE finance ADD COLUMN staff_id INTEGER REFERENCES users(id) ON DELETE SET NULL")
        have = {r["name"] for r in c.execute("PRAGMA table_info(users)")}
        for col, ddl in (("is_director", "INTEGER NOT NULL DEFAULT 0"), ("telegram_chat_id", "TEXT"), ("monthly_cost", "REAL NOT NULL DEFAULT 0"), ("job_role", "TEXT NOT NULL DEFAULT ''"),
                         ("title", "TEXT NOT NULL DEFAULT ''"), ("avatar", "TEXT NOT NULL DEFAULT ''")):
            if col not in have:
                c.execute(f"ALTER TABLE users ADD COLUMN {col} {ddl}")
        if "done" not in {r["name"] for r in c.execute("PRAGMA table_info(events)")}:
            c.execute("ALTER TABLE events ADD COLUMN done INTEGER NOT NULL DEFAULT 0")  # 1 = đã hoàn thành
        if "src" not in {r["name"] for r in c.execute("PRAGMA table_info(events)")}:
            c.execute("ALTER TABLE events ADD COLUMN src TEXT NOT NULL DEFAULT ''")  # 'fin:...' = lịch tự tạo từ sổ thu chi
        if "client_id" not in {r["name"] for r in c.execute("PRAGMA table_info(attachments)")}:
            c.execute("ALTER TABLE attachments ADD COLUMN client_id INTEGER REFERENCES clients(id) ON DELETE CASCADE")
        ensure_director(c)
        have = {r["name"] for r in c.execute("PRAGMA table_info(finance)")}
        for col, ddl in (("source", "TEXT NOT NULL DEFAULT 'manual'"), ("due_date", "TEXT NOT NULL DEFAULT ''"),
                         ("seq", "INTEGER NOT NULL DEFAULT 0")):
            if col not in have:
                c.execute(f"ALTER TABLE finance ADD COLUMN {col} {ddl}")
        for col, ddl in (("for_month", "TEXT NOT NULL DEFAULT ''"), ("recurring_id", "INTEGER")):
            if col not in {r["name"] for r in c.execute("PRAGMA table_info(finance)")}:
                c.execute(f"ALTER TABLE finance ADD COLUMN {col} {ddl}")
        c.execute("CREATE TABLE IF NOT EXISTS recurring(id INTEGER PRIMARY KEY, name TEXT NOT NULL, amount REAL NOT NULL DEFAULT 0, "
                  "pay_day REAL NOT NULL DEFAULT 10, month_offset REAL NOT NULL DEFAULT 1, active REAL NOT NULL DEFAULT 1, "
                  "start_month TEXT NOT NULL DEFAULT '', created_at REAL, updated_at REAL)")
        # khoản đã tự tạo: xoá rồi thì không tạo lại
        c.execute("CREATE TABLE IF NOT EXISTS auto_log(key TEXT NOT NULL, for_month TEXT NOT NULL, amount REAL NOT NULL DEFAULT 0, PRIMARY KEY(key, for_month))")
        have = {r["name"] for r in c.execute("PRAGMA table_info(tasks)")}
        for col, ddl in (("approval", "TEXT NOT NULL DEFAULT 'approved'"), ("approved_by", "INTEGER"),
                         ("reject_reason", "TEXT NOT NULL DEFAULT ''"), ("link", "TEXT NOT NULL DEFAULT ''"),
                         ("checklist", "TEXT NOT NULL DEFAULT '[]'")):
            if col not in have:
                c.execute(f"ALTER TABLE tasks ADD COLUMN {col} {ddl}")
        c.execute("UPDATE tasks SET status='doing' WHERE status='todo'")  # đã bỏ trạng thái "Cần làm"
        pcols = {r["name"] for r in c.execute("PRAGMA table_info(projects)")}
        for col, ddl in (("duration_type", "TEXT NOT NULL DEFAULT ''"), ("deal_status", "TEXT NOT NULL DEFAULT 'won'"),
                         ("scope", "TEXT NOT NULL DEFAULT ''"), ("scope_types", "TEXT NOT NULL DEFAULT ''")):
            if col not in pcols:
                c.execute(f"ALTER TABLE projects ADD COLUMN {col} {ddl}")  # dự án cũ coi như đã chốt
        if "kind" not in {r["name"] for r in c.execute("PRAGMA table_info(attachments)")}:
            c.execute("ALTER TABLE attachments ADD COLUMN kind TEXT NOT NULL DEFAULT 'file'")
        acols = {r["name"] for r in c.execute("PRAGMA table_info(attachments)")}
        for col, ddl in (("doc_type", "TEXT NOT NULL DEFAULT 'contract'"), ("doc_status", "TEXT NOT NULL DEFAULT 'signed'"),
                         ("signed_date", "TEXT NOT NULL DEFAULT ''"), ("doc_note", "TEXT NOT NULL DEFAULT ''"), ("doc_title", "TEXT NOT NULL DEFAULT ''")):
            if col not in acols:  # tài liệu hợp đồng/nghiệm thu: loại, trạng thái, ngày ký, ghi chú
                c.execute(f"ALTER TABLE attachments ADD COLUMN {col} {ddl}")
        if "start_date" not in have:
            c.execute("ALTER TABLE tasks ADD COLUMN start_date TEXT NOT NULL DEFAULT ''")
        if "task_type" not in have:
            c.execute("ALTER TABLE tasks ADD COLUMN task_type TEXT NOT NULL DEFAULT ''")
        if "scope_item" not in have:
            c.execute("ALTER TABLE tasks ADD COLUMN scope_item TEXT NOT NULL DEFAULT ''")
        if "done_review" not in have:
            c.execute("ALTER TABLE tasks ADD COLUMN done_review TEXT NOT NULL DEFAULT ''")
            c.execute("ALTER TABLE tasks ADD COLUMN review_note TEXT NOT NULL DEFAULT ''")
        if "due_by" not in have:  # ai đặt hạn hiện tại: nhân viên chỉ tự sửa được hạn do chính mình đặt
            c.execute("ALTER TABLE tasks ADD COLUMN due_by INTEGER")
            c.execute("UPDATE tasks SET due_by=created_by WHERE due_date!=''")
            for a in c.execute("SELECT entity_id,user_id,action,detail FROM activity WHERE entity='task' AND action IN ('update','extend_approve') ORDER BY id").fetchall():
                if a["action"] == "extend_approve" or "due_date" in json.loads(a["detail"] or "{}"):
                    c.execute("UPDATE tasks SET due_by=? WHERE id=?", (a["user_id"], a["entity_id"]))
        if "push_state" not in {r["name"] for r in c.execute("PRAGMA table_info(notifications)")}:  # 1 = chờ đẩy về điện thoại
            c.execute("ALTER TABLE notifications ADD COLUMN push_state INTEGER NOT NULL DEFAULT 0")
        if "completed_at" not in have:
            c.execute("ALTER TABLE tasks ADD COLUMN completed_at REAL")
            c.execute("UPDATE tasks SET completed_at=updated_at WHERE status='done'")


def team_code():
    env = os.environ.get("TEAM_CODE")
    if env:
        return env
    with db() as c:
        r = c.execute("SELECT v FROM meta WHERE k='team_code'").fetchone()
        if r:
            return r["v"]
        code = secrets.token_urlsafe(6)
        c.execute("INSERT INTO meta VALUES('team_code',?)", (code,))
        return code


def hash_pw(pw, salt):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 600_000)


# ---- khai báo bảng: (kiểu, tham số, bắt buộc, mặc định)
def txt(n, req=False): return ("t", n, req, "")
def fk(tbl, req=False): return ("fk", tbl, req, None)
def enum(vals): return ("e", vals, False, vals[0])
def num(req=False): return ("n", None, req, 0)
DOC_TYPES = {"contract": "Hợp đồng", "appendix": "Phụ lục hợp đồng", "quote": "Báo giá", "acceptance": "Biên bản nghiệm thu",
             "handover": "Biên bản bàn giao", "liquidation": "Biên bản thanh lý", "other": "Tài liệu khác"}
DOC_STATUS = {"draft": "Nháp", "sent": "Đã gửi khách", "signed": "Đã ký"}
FILE_FIELDS = ("id", "task_id", "project_id", "filename", "size", "user_id", "created_at", "kind", "doc_type", "doc_status", "signed_date", "doc_note", "doc_title")


def doc_meta(get):
    """Đọc và kiểm tra thông tin tài liệu hợp đồng/nghiệm thu từ một hàm lấy giá trị theo tên."""
    typ, st = get("doc_type") or "contract", get("doc_status") or "signed"
    if typ not in DOC_TYPES:
        raise Err(400, "Loại tài liệu không hợp lệ")
    if st not in DOC_STATUS:
        raise Err(400, "Trạng thái tài liệu không hợp lệ")
    d = (get("signed_date") or "").strip()
    if d:
        try:
            datetime.strptime(d, "%Y-%m-%d")
        except ValueError:
            raise Err(400, "Ngày ký không hợp lệ")
    return {"doc_type": typ, "doc_status": st, "signed_date": d, "doc_note": (get("doc_note") or "").strip()[:500],
            "doc_title": (get("doc_title") or "").strip()[:150]}


def dt(req=False): return ("d", None, req, "")


T = {
    "clients": {"w": ("admin", "pm"), "order": "name", "f": {
        "name": txt(120, True), "contact": txt(120), "email": txt(120), "phone": txt(40), "note": txt(2000),
        "stage": enum(("prospect", "negotiating", "won", "lost")), "wait_reason": txt(500), "lost_reason": txt(500),
        "source": txt(80), "need": txt(1000), "expected_value": num(), "win_prob": num(),
        "owner_id": fk("users"), "next_contact": dt(),
        # hồ sơ doanh nghiệp: chủ DN / người đại diện, ngành nghề, khu vực, địa chỉ, website, quy mô, mã số thuế
        "boss_name": txt(120), "industry": txt(80), "province": txt(80), "address": txt(240), "website": txt(200),
        "company_size": enum(("", "micro", "small", "medium", "large")), "tax_code": txt(20)}},
    # khung văn bản: mỗi văn bản (hợp đồng, hóa đơn, biên bản nghiệm thu, đề nghị thanh toán) lưu thông tin nhập ở cột data (JSON)
    "documents": {"w": ("admin", "pm"), "r": ("admin", "pm"), "order": "doc_date DESC, id DESC", "f": {
        "kind": enum(("contract", "invoice", "acceptance", "payment", "company")), "number": txt(60), "title": txt(200),
        "status": enum(("draft", "sent", "signed", "paid")), "doc_date": dt(), "project_id": fk("projects"),
        "client_id": fk("clients"), "data": txt(40000)}},
    "client_contacts": {"w": ("admin", "pm"), "r": ("admin", "pm"), "order": "contact_date DESC, id DESC", "f": {
        "client_id": fk("clients", True), "contact_date": dt(True),
        "channel": enum(("call", "meeting", "email", "chat", "other")), "content": txt(1000, True)}},
    "projects": {"w": ("admin", "pm"), "order": "name", "f": {
        "name": txt(160, True), "client_id": fk("clients"), "pm_id": fk("users"),
        "status": enum(("planning", "active", "paused", "done")), "budget": num(),
        "start_date": dt(), "end_date": dt(), "description": txt(2000),
        "duration_type": enum(("", "short", "long")), "deal_status": enum(("won", "unsure", "waiting")),
        "scope": txt(5000), "scope_types": txt(200)}},
    "tasks": {"w": ("admin", "pm"), "order": "updated_at DESC", "f": {
        "project_id": fk("projects", True), "title": txt(200, True), "description": txt(2000),
        "assignee_id": fk("users"), "status": enum(("todo", "doing", "blocked", "done")),
        "priority": enum(("normal", "low", "high")), "due_date": dt(), "start_date": dt(),
        "task_type": enum(("", "content", "script", "design", "video_edit", "video_shoot", "photo", "retouch", "ads", "plan", "other")), "blocked_reason": txt(500),
        "link": txt(500), "checklist": txt(6000), "scope_item": txt(300)}},
    "timesheets": {"w": ("admin", "pm", "staff"), "order": "work_date DESC, id DESC", "f": {
        "project_id": fk("projects", True), "task_id": fk("tasks"), "work_date": dt(True),
        "hours": num(True), "note": txt(300)}},
    "events": {"w": ("admin",), "r": ("admin",), "order": "start_at", "f": {
        "title": txt(200, True), "start_at": ("dtm", None, True, ""), "end_at": ("dtm", None, False, ""),
        "note": txt(1000), "remind_min": num(), "done": num()}},
    "finance": {"w": ("admin",), "order": "entry_date DESC, id DESC", "f": {
        "project_id": fk("projects"), "kind": enum(("income", "expense")), "category": txt(80),
        "amount": num(True), "entry_date": dt(), "status": enum(("planned", "paid")), "note": txt(300),
        "due_date": dt(), "exp_type": enum(("", "interest", "tax", "salary", "bonus")), "staff_id": fk("users"), "for_month": txt(7)}},
    "recurring": {"w": ("admin",), "r": ("admin",), "order": "name", "f": {
        "name": txt(80, True), "amount": num(True), "pay_day": num(), "month_offset": num(), "active": num()}},
}


def add_month(ym, n=1):
    y, m = divmod(int(ym[:4]) * 12 + int(ym[5:7]) - 1 + n, 12)
    return f"{y}-{m + 1:02d}"


def month_day(ym, day):
    last = date.fromisoformat(add_month(ym) + "-01") - timedelta(days=1)
    return f"{ym}-{min(int(day), last.day):02d}"


def acc_month(r):
    """Tháng mà khoản tiền THUỘC VỀ. Lương trả/đến hạn tháng này là lương tháng trước, trừ khi ghi rõ for_month."""
    if r["for_month"]:
        return r["for_month"]
    d = (r["entry_date"] if r["status"] == "paid" else r["due_date"]) or r["due_date"] or r["entry_date"]
    if not d:
        return ""
    return add_month(d[:7], -1) if r["exp_type"] == "salary" else d[:7]


def ensure_auto(c):
    """Tạo khoản chi dự kiến cho lương (hạn ngày 10 tháng sau) và khoản cố định, từ tháng bật tính năng đến tháng kế tiếp."""
    cur = vn_now().date().isoformat()[:7]
    c.execute("INSERT INTO auto_log(key,for_month) SELECT 'start',? WHERE NOT EXISTS(SELECT 1 FROM auto_log WHERE key='start')", (cur,))
    m = c.execute("SELECT for_month FROM auto_log WHERE key='start'").fetchone()["for_month"]
    recs = c.execute("SELECT * FROM recurring WHERE active=1").fetchall()
    users = c.execute("SELECT id,monthly_cost FROM users WHERE active=1 AND monthly_cost>0").fetchall()
    manual = {(r["staff_id"], acc_month(r)) for r in c.execute("SELECT * FROM finance WHERE exp_type='salary' AND source!='auto'")}
    # người đã nghỉ/bỏ mức lương, khoản cố định đã tắt/xoá: bỏ khoản CHƯA TRẢ từ tháng này trở đi
    live = {f"u:{u['id']}" for u in users} | {f"r:{r['id']}" for r in recs}
    for g in c.execute("SELECT key,for_month FROM auto_log WHERE key!='start' AND for_month>=?", (cur,)).fetchall():
        if g["key"] not in live:
            kind, i = g["key"].split(":")
            col = "staff_id" if kind == "u" else "recurring_id"
            if c.execute(f"DELETE FROM finance WHERE source='auto' AND status='planned' AND {col}=? AND for_month=?", (int(i), g["for_month"])).rowcount:
                c.execute("DELETE FROM auto_log WHERE key=? AND for_month=?", (g["key"], g["for_month"]))

    def make(key, month, amount, due, category, exp_type, staff, rec):
        g = c.execute("SELECT amount FROM auto_log WHERE key=? AND for_month=?", (key, month)).fetchone()
        col, ident = ("staff_id", staff) if staff else ("recurring_id", rec)
        if not g:
            now = time.time()
            c.execute("INSERT INTO finance(kind,category,amount,entry_date,status,note,source,due_date,exp_type,staff_id,recurring_id,for_month,created_at,updated_at) "
                      "VALUES('expense',?,?,'','planned','Tự tạo hàng tháng','auto',?,?,?,?,?,?,?)", (category, amount, due, exp_type, staff, rec, month, now, now))
            c.execute("INSERT INTO auto_log(key,for_month,amount) VALUES(?,?,?)", (key, month, amount))
        elif month >= cur:  # đổi mức tiền/ngày trả: cập nhật khoản chưa trả (không đè khoản đã sửa tay số tiền)
            if c.execute(f"UPDATE finance SET amount=?,category=?,due_date=? WHERE source='auto' AND status='planned' AND {col}=? "
                         "AND for_month=? AND amount=?", (amount, category, due, ident, month, g["amount"])).rowcount:
                c.execute("UPDATE auto_log SET amount=? WHERE key=? AND for_month=?", (amount, key, month))

    while m <= add_month(cur):
        for u in users:
            if (u["id"], m) in manual:  # đã ghi tay lương tháng này: bỏ khoản tự tạo để không tính hai lần
                c.execute("DELETE FROM finance WHERE source='auto' AND status='planned' AND staff_id=? AND for_month=?", (u["id"], m))
            else:
                make(f"u:{u['id']}", m, u["monthly_cost"], month_day(add_month(m), 10), "Lương", "salary", u["id"], None)
        for r in recs:
            if m >= r["start_month"]:
                make(f"r:{r['id']}", m, r["amount"], month_day(add_month(m, int(r["month_offset"])), r["pay_day"]), r["name"], "", None, r["id"])
        m = add_month(m)



class Err(Exception):
    def __init__(self, code, msg):
        self.code, self.msg = code, msg


def clean(c, spec, d, create):
    out = {}
    for k, (kind, arg, req, dflt) in spec.items():
        if k not in d:
            if create:
                if req:
                    raise Err(400, f"Thiếu trường bắt buộc: {k}")
                out[k] = dflt
            continue
        v = d[k]
        if kind == "t":
            v = ("" if v is None else str(v)).strip()[:arg]
            if req and not v:
                raise Err(400, f"Trường {k} không được để trống")
        elif kind == "fk":
            if v in (None, ""):
                if req:
                    raise Err(400, f"Thiếu trường bắt buộc: {k}")
                v = None
            else:
                if isinstance(v, bool) or not isinstance(v, int) or not c.execute(
                        f"SELECT 1 FROM {arg} WHERE id=?", (v,)).fetchone():
                    raise Err(400, f"Giá trị {k} không hợp lệ")
        elif kind == "e":
            if v not in arg:
                raise Err(400, f"Giá trị {k} không hợp lệ")
        elif kind == "n":
            if v in (None, ""):
                if req:
                    raise Err(400, f"Thiếu trường bắt buộc: {k}")
                v = 0
            try:
                v = float(v)
            except (TypeError, ValueError):
                raise Err(400, f"{k} phải là số")
            if not math.isfinite(v) or v < 0 or v > 1e13:
                raise Err(400, f"{k} không hợp lệ")
        elif kind == "dtm":
            if not v:
                if req:
                    raise Err(400, f"Thiếu thời gian: {k}")
                v = ""
            else:
                try:
                    datetime.fromisoformat(str(v))
                except ValueError:
                    raise Err(400, f"Thời gian {k} không hợp lệ")
                v = str(v)[:16]
        elif kind == "d":
            if not v:
                if req:
                    raise Err(400, f"Thiếu ngày: {k}")
                v = ""
            else:
                try:
                    date.fromisoformat(str(v))
                except ValueError:
                    raise Err(400, f"Ngày {k} không hợp lệ")
                v = str(v)
        out[k] = v
    return out


CSV_ALIASES = {
    "name": "name", "tên": "name", "tên khách hàng": "name", "khách hàng": "name", "công ty": "name",
    "contact": "contact", "người liên hệ": "contact", "liên hệ": "contact",
    "email": "email", "phone": "phone", "điện thoại": "phone", "sđt": "phone", "số điện thoại": "phone",
    "source": "source", "nguồn": "source", "nguồn khách": "source",
    "need": "need", "nhu cầu": "need",
    "expected_value": "expected_value", "giá trị dự kiến": "expected_value", "giá trị": "expected_value",
    "next_contact": "next_contact", "ngày liên hệ tiếp theo": "next_contact",
    "note": "note", "ghi chú": "note",
    "boss_name": "boss_name", "chủ doanh nghiệp": "boss_name", "chủ": "boss_name", "người đại diện": "boss_name", "giám đốc": "boss_name",
    "industry": "industry", "ngành": "industry", "ngành nghề": "industry", "lĩnh vực": "industry",
    "province": "province", "tỉnh": "province", "tỉnh/thành": "province", "tỉnh thành": "province", "thành phố": "province", "khu vực": "province",
    "address": "address", "địa chỉ": "address", "website": "website", "web": "website",
    "tax_code": "tax_code", "mst": "tax_code", "mã số thuế": "tax_code"}


def find_dup(c, m, exclude):
    digits = lambda s: "".join(ch for ch in (s or "") if ch.isdigit())
    name, email, phone = m["name"].strip().lower(), (m.get("email") or "").lower(), digits(m.get("phone"))
    for r in c.execute("SELECT id,name,email,phone FROM clients"):
        if r["id"] == exclude:
            continue
        if (name and name == r["name"].strip().lower()) or (email and email == r["email"].lower()) \
                or (len(phone) >= 8 and phone == digits(r["phone"])):
            return r["name"]
    return None


# ---- Giám đốc: lịch riêng, bản nhắc sáng/tối, Telegram ----
VN = timezone(timedelta(hours=float(os.environ.get("TZ_HOURS", "7"))))
TG_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TG_API = os.environ.get("TELEGRAM_API", "https://api.telegram.org").rstrip("/")
RETRY_SECS = float(os.environ.get("RETRY_SECS", "60"))
TG_POLL = os.environ.get("TELEGRAM_POLL", "1") != "0"  # đặt 0 khi chung bot với chương trình khác (chỉ gửi tin, không nghe)
TG_USER = None  # username của bot, lấy bằng getMe khi khởi động
WEEKDAY = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ nhật"]


class TgError(Exception):
    pass


def tg_call(method, params, timeout=10):
    """Gọi Telegram Bot API. Không bao giờ để lộ token trong thông báo lỗi."""
    req = urllib.request.Request(f"{TG_API}/bot{TG_TOKEN}/{method}", data=json.dumps(params).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            res = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise TgError(f"HTTP {e.code}") from None
    except Exception as e:  # noqa
        raise TgError(type(e).__name__) from None
    if not res.get("ok"):
        raise TgError(str(res.get("description", "lỗi không rõ"))[:120])
    return res["result"]


def tg_send(chat_id, text, as_html=False):
    msg = {"chat_id": chat_id, "text": text if as_html else text[:3900], "disable_web_page_preview": True}
    if as_html:
        msg["parse_mode"] = "HTML"
    tg_call("sendMessage", msg)


# ---- Web Push (thông báo đẩy trên thiết bị): VAPID + mã hoá aes128gcm (RFC 8291/8292), dùng thư viện `cryptography` nếu có ----
try:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    PUSH_OK = True
except ImportError:  # không có thư viện: tính năng tự tắt, Telegram vẫn chạy
    PUSH_OK = False
PUSH_ALLOW_HTTP = bool(os.environ.get("PUSH_ALLOW_HTTP"))  # chỉ dùng khi chạy test
_vapid_cache = {}


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def b64d(s):
    return base64.urlsafe_b64decode(str(s) + "=" * (-len(str(s)) % 4))


def vapid_keys(c):
    """Khoá VAPID tạo một lần, lưu trong bảng meta. Trả về (khoá riêng, khoá công khai dạng base64url)."""
    if "k" in _vapid_cache:
        return _vapid_cache["k"]
    m = {r["k"]: r["v"] for r in c.execute("SELECT k,v FROM meta WHERE k IN ('vapid_priv')")}
    if m.get("vapid_priv"):
        key = ec.derive_private_key(int.from_bytes(b64d(m["vapid_priv"]), "big"), ec.SECP256R1())
    else:
        key = ec.generate_private_key(ec.SECP256R1())
        c.execute("INSERT OR REPLACE INTO meta(k,v) VALUES('vapid_priv',?)", (b64u(key.private_numbers().private_value.to_bytes(32, "big")),))
    pub = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    _vapid_cache["k"] = (key, b64u(pub))
    return _vapid_cache["k"]


def vapid_header(c, endpoint):
    key, pub = vapid_keys(c)
    sub = c.execute("SELECT v FROM meta WHERE k='vapid_sub'").fetchone()
    u = urlparse(endpoint)
    claims = {"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": sub["v"] if sub else "mailto:admin@example.com"}
    signing = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}).encode()) + "." + b64u(json.dumps(claims).encode())
    r, s = decode_dss_signature(key.sign(signing.encode(), ec.ECDSA(hashes.SHA256())))
    return f"vapid t={signing}.{b64u(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}, k={pub}"


def push_encrypt(payload, p256dh, auth):
    """Mã hoá nội dung theo RFC 8291 (aes128gcm). p256dh, auth: bytes do trình duyệt cung cấp."""
    eph = ec.generate_private_key(ec.SECP256R1())
    eph_pub = eph.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    ua_pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), p256dh)
    secret = eph.exchange(ec.ECDH(), ua_pub)
    ikm = HKDF(hashes.SHA256(), 32, auth, b"WebPush: info\0" + p256dh + eph_pub).derive(secret)
    salt = os.urandom(16)
    cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\0").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\0").derive(ikm)
    body = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    return salt + (4096).to_bytes(4, "big") + bytes([len(eph_pub)]) + eph_pub + body


def push_endpoint_ok(url):
    u = urlparse(str(url))
    host = (u.hostname or "").lower()
    if len(str(url)) > 600 or not host:
        return False
    if PUSH_ALLOW_HTTP:
        return u.scheme in ("http", "https")
    return u.scheme == "https" and host not in ("localhost",) and not host.replace(".", "").replace(":", "").isdigit() and "." in host


def push_send_one(c, sub, title, body, url="/"):
    """Gửi một thông báo tới một thiết bị. Trả về True nếu dịch vụ đẩy nhận; xoá thiết bị khi nó đã bị thu hồi (404/410)."""
    data = push_encrypt(json.dumps({"title": title, "body": body[:300], "url": url}).encode(), b64d(sub["p256dh"]), b64d(sub["auth"]))
    req = urllib.request.Request(sub["endpoint"], data=data, method="POST", headers={
        "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": "3600", "Urgency": "high",
        "Authorization": vapid_header(c, sub["endpoint"])})
    try:
        with urllib.request.urlopen(req, timeout=10):
            return True
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            c.execute("DELETE FROM push_subs WHERE id=?", (sub["id"],))
        return False
    except Exception:  # noqa
        return False


def push_send(c, uid, title, body, url="/"):
    """Gửi tới mọi thiết bị đã bật của người dùng. Trả về số thiết bị nhận được."""
    if not PUSH_OK:
        return 0
    subs = c.execute("SELECT * FROM push_subs WHERE user_id=?", (uid,)).fetchall()
    c.commit()  # nhả khoá ghi trước khi gọi mạng
    ok = sum(1 for s in subs if push_send_one(c, s, title, body, url))
    return ok


def push_count(c, uid):
    return c.execute("SELECT COUNT(*) n FROM push_subs WHERE user_id=?", (uid,)).fetchone()["n"] if PUSH_OK else 0


SW_JS = '''self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("push", e => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (x) { d = {body: e.data ? e.data.text() : ""}; }
  e.waitUntil(self.registration.showNotification(d.title || "Inner Agency", {body: d.body || "", data: {url: d.url || "/"}}));
});
self.addEventListener("notificationclick", e => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || "/";
  e.waitUntil(self.clients.matchAll({type: "window", includeUncontrolled: true}).then(list => {
    for (const c of list) { if ("focus" in c) { c.navigate(url).catch(() => {}); return c.focus(); } }
    return self.clients.openWindow(url);
  }));
});
'''
MANIFEST = json.dumps({"name": "Inner Agency", "short_name": "Inner Agency", "start_url": "/", "display": "standalone",
                       "background_color": "#f4f8f7", "theme_color": "#005a50"})


def vn_now():
    return datetime.now(VN).replace(tzinfo=None)


def fmt_day(d):
    return f"{WEEKDAY[d.weekday()]} {d.day:02d}/{d.month:02d}/{d.year}"


def money_vn(n):
    return f"{int(round(n)):,}".replace(",", ".") + " đ"


def short_date(s):
    return f"{s[8:10]}/{s[5:7]}" if s else ""


def get_cfg(c):
    m = {r["k"]: r["v"] for r in c.execute("SELECT k,v FROM meta WHERE k IN ('morning_at','evening_at')")}
    return {"morning_at": m.get("morning_at") or os.environ.get("MORNING_AT", "08:00"),
            "evening_at": m.get("evening_at") or os.environ.get("EVENING_AT", "18:00")}


def director_row(c):
    return c.execute("SELECT * FROM users WHERE is_director=1 AND active=1 AND role='admin' LIMIT 1").fetchone()


def sync_fin_events(c):
    """Lịch Giám đốc theo sổ thu chi: mỗi (hạn, thu/chi) còn khoản dự kiến có một sự kiện; thu/chi hết hoặc dời hạn thì tự đóng.
    Đánh dấu xong bằng tay thì giữ nguyên, chỉ mở lại khi danh sách khoản của ngày đó thay đổi."""
    dr = director_row(c)
    if not dr:
        return
    groups = {}
    for r in c.execute("SELECT f.kind,f.amount,f.category,f.due_date,COALESCE(p.name,'') project,COALESCE(u.name,'') staff "
                       "FROM finance f LEFT JOIN projects p ON p.id=f.project_id LEFT JOIN users u ON u.id=f.staff_id "
                       "WHERE f.status='planned' AND f.due_date!='' ORDER BY f.due_date,f.id"):
        groups.setdefault(f"fin:{r['kind']}:{r['due_date']}", []).append(r)
    old = {r["src"]: r for r in c.execute("SELECT * FROM events WHERE owner_id=? AND src LIKE 'fin:%'", (dr["id"],))}
    money = lambda n: f"{int(round(n)):,}".replace(",", ".") + "đ"
    now = time.time()
    for src, rows in groups.items():
        _, kind, day = src.split(":")
        head = "💰 Thu" if kind == "income" else "💸 Chi"
        title = f"{head} {money(sum(r['amount'] for r in rows))} ({len(rows)} khoản)"
        note = "\n".join(" · ".join(x for x in (r["project"], r["category"], r["staff"], money(r["amount"])) if x) for r in rows)[:1000]
        e = old.get(src)
        if e is None:
            c.execute("INSERT INTO events(owner_id,title,start_at,note,remind_min,src,created_at,updated_at) VALUES(?,?,?,?,30,?,?,?)",
                      (dr["id"], title, day + "T09:00", note, src, now, now))
        elif e["note"] != note or e["title"] != title:
            c.execute("UPDATE events SET title=?,note=?,done=0,updated_at=? WHERE id=?", (title, note, now, e["id"]))
    closed = "\n(đã hết khoản chờ)"
    for src, e in old.items():
        if src not in groups and not e["note"].endswith(closed):
            c.execute("UPDATE events SET done=1,note=?,updated_at=? WHERE id=?", (e["note"] + closed, now, e["id"]))


def ensure_director(c):
    if director_row(c):
        return
    r = c.execute("SELECT id FROM users WHERE role='admin' AND active=1 ORDER BY id LIMIT 1").fetchone()
    if r:
        c.execute("UPDATE users SET is_director=0")
        c.execute("UPDATE users SET is_director=1 WHERE id=?", (r["id"],))


def brief_data(c, uid, day):
    d0 = date.fromisoformat(day)
    nxt = (d0 + timedelta(days=1)).isoformat()
    lo = datetime(d0.year, d0.month, d0.day, tzinfo=VN).timestamp()
    hi = lo + 86400

    def q(sql, *a):
        return [dict(r) for r in c.execute(sql, a)]
    ev = "SELECT title,start_at,end_at FROM events WHERE owner_id=? AND substr(start_at,1,10)=? ORDER BY start_at"
    base = ("SELECT t.id,t.title,t.due_date,t.status,t.blocked_reason,t.blocked_since,p.name project,u.name assignee "
            "FROM tasks t LEFT JOIN projects p ON p.id=t.project_id LEFT JOIN users u ON u.id=t.assignee_id "
            "WHERE t.approval='approved' AND t.status!='done'")
    done, seen = [], set()
    for r in c.execute("SELECT a.entity_id,a.label,a.detail,u.name who FROM activity a LEFT JOIN users u ON u.id=a.user_id "
                       "WHERE a.entity='task' AND a.action='update' AND a.created_at>=? AND a.created_at<? ORDER BY a.id", (lo, hi)):
        st = json.loads(r["detail"]).get("status")
        if st and st[1] == "done" and r["entity_id"] not in seen:
            cur = c.execute("SELECT status FROM tasks WHERE id=?", (r["entity_id"],)).fetchone()
            if cur and cur["status"] == "done":
                seen.add(r["entity_id"])
                done.append({"title": r["label"], "by": r["who"] or ""})
    return {
        "events": q(ev, uid, day), "events_next": q(ev, uid, nxt),
        "due_today": q(base + " AND t.due_date=? ORDER BY t.title", day),
        "overdue": q(base + " AND t.due_date!='' AND t.due_date<? ORDER BY t.due_date", day),
        "blocked": q(base + " AND t.status='blocked' ORDER BY t.blocked_since"),
        "pending": c.execute("SELECT COUNT(*) n FROM tasks WHERE approval='pending'").fetchone()["n"],
        "follow": q("SELECT name,stage,next_contact FROM clients WHERE stage IN ('prospect','negotiating') "
                    "AND next_contact!='' AND next_contact<=? ORDER BY next_contact", day),
        "done": done,
        "fin_due": q("SELECT f.kind,f.amount,f.category,f.due_date,p.name project FROM finance f LEFT JOIN projects p ON p.id=f.project_id "
                     "WHERE f.status='planned' AND f.due_date!='' AND f.due_date<=? ORDER BY f.due_date", day),
        "hours": q("SELECT u.name,SUM(t.hours) h FROM timesheets t JOIN users u ON u.id=t.user_id "
                   "WHERE t.work_date=? GROUP BY u.id ORDER BY h DESC", day),
        "fin": {r["kind"]: r["s"] for r in c.execute(
            "SELECT kind,SUM(amount) s FROM finance WHERE entry_date=? AND status='paid' AND exp_type!='salary' GROUP BY kind", (day,))}}


def brief_sections(kind, data, day, now=None):
    d0 = date.fromisoformat(day)
    now = now or vn_now()

    def sec(title, items, empty, cap=6):
        n = len(items)
        return {"title": title, "items": items[:cap] + ([f"…và {n - cap} mục khác"] if n > cap else []), "empty": empty}
    ev = lambda rows: [f"{e['start_at'][11:16]} {e['title']}" for e in rows]
    due = [f"{t['title']} · {t['project'] or '—'} · {t['assignee'] or 'chưa giao'}" for t in data["due_today"]]
    late = [f"{t['title']} · hạn {short_date(t['due_date'])} · {t['assignee'] or 'chưa giao'}" for t in data["overdue"]]
    blocked = []
    for t in data["blocked"]:
        days = int((time.time() - t["blocked_since"]) // 86400) if t["blocked_since"] else 0
        blocked.append(f"{t['title']} — {t['blocked_reason']}" + (f" ({days} ngày)" if days else ""))
    if kind == "morning":
        title = f"Chào buổi sáng — {fmt_day(d0)}"
        secs = [sec("Lịch hôm nay", ev(data["events"]), "Không có lịch."),
                sec("Việc đến hạn hôm nay", due, "Không có việc đến hạn hôm nay."),
                sec("Việc trễ hạn", late, "Không có việc trễ hạn."),
                sec("Việc đang bị nghẽn", blocked, "Không có việc nào bị nghẽn."),
                sec("Chờ bạn duyệt", [f"{data['pending']} task nhân viên đề xuất"] if data["pending"] else [], "Không có task chờ duyệt."),
                sec("Khoản thu chi đến hạn", [f"{'Thu' if x['kind'] == 'income' else 'Chi'} {money_vn(x['amount'])} · {x['project'] or 'chung'}"
                                              + (f" · {x['category']}" if x["category"] else "")
                                              + (f" · trễ {(d0 - date.fromisoformat(x['due_date'])).days} ngày" if x["due_date"] < day else " · hôm nay") for x in data["fin_due"]],
                    "Không có khoản thu chi nào đến hạn."),
                sec("Khách cần liên hệ", [f"{x['name']} · {'đang chốt' if x['stage'] == 'negotiating' else 'dự kiến'} · hẹn {short_date(x['next_contact'])}" for x in data["follow"]], "Không có khách đến hạn liên hệ.")]
    else:
        total = sum(h["h"] for h in data["hours"])
        fin = [f"Thu: {money_vn(data['fin']['income'])}" if "income" in data["fin"] else "",
               f"Chi: {money_vn(data['fin']['expense'])}" if "expense" in data["fin"] else ""]
        title = f"Tổng kết ngày — {fmt_day(d0)}"
        secs = [sec("Việc hoàn thành hôm nay", [f"{t['title']}" + (f" · {t['by']}" if t["by"] else "") for t in data["done"]], "Hôm nay chưa có việc nào hoàn thành."),
                sec("Việc hạn hôm nay còn dở", due, "Không còn việc nào dở trong hạn hôm nay."),
                sec("Việc trễ hạn", late, "Không có việc trễ hạn."),
                sec("Việc đang bị nghẽn", blocked, "Không có việc nào bị nghẽn."),
                sec("Giờ làm", [f"{h['name']}: {round(h['h'], 2)} giờ" for h in data["hours"]] + ([f"Tổng: {round(total, 2)} giờ"] if len(data["hours"]) > 1 else []), "Chưa ghi giờ làm nào."),
                sec("Thu chi đã thực hiện", [x for x in fin if x], "Không có khoản thu chi nào."),
                sec("Lịch ngày mai", ev(data["events_next"]), "Ngày mai chưa có lịch.")]
    return {"title": title, "sections": secs, "partial": kind == "evening" and now.date() == d0 and now.hour < 18}


def brief_text(brief):
    out = [brief["title"], ""]
    for s in brief["sections"]:
        out.append("▸ " + s["title"])
        out += ["• " + i for i in s["items"]] if s["items"] else ["  " + s["empty"]]
        out.append("")
    return "\n".join(out).strip()[:3900]


BRIEF_MARKS = (("trễ", "🔴"), ("nghẽn", "🔴"), ("hoàn thành", "🟢"), ("thu chi", "💰"), ("lịch", "📅"), ("khách", "📞"), ("giờ làm", "⏱"))


def brief_html(content):
    """Bản gửi Telegram của bản nhắc: in đậm tiêu đề và đầu mục, đánh dấu màu bằng biểu tượng."""
    out = []
    for i, line in enumerate(content.split("\n")):
        if i == 0:
            line = f"<b>📊 {html.escape(line, quote=False)}</b>"
        elif line.startswith("▸ "):
            mark = next((m for word, m in BRIEF_MARKS if word in line.lower()), "🟡")
            line = f"{mark} <b>{html.escape(line[2:], quote=False)}</b>"
        else:
            line = html.escape(line, quote=False)
        out.append(line)
    return "\n".join(out)


def handle_update(u):
    msg = u.get("message") or {}
    chat = msg.get("chat") or {}
    if chat.get("type") != "private":
        return
    text = (msg.get("text") or "").strip()
    parts = text.split()
    cid = str(chat.get("id"))
    if len(parts) == 2 and parts[0] == "/start":
        reply = "Mã liên kết không hợp lệ hoặc đã hết hạn. Hãy tạo mã mới trong ứng dụng (mục Hôm nay)."
        with db() as c:
            r = c.execute("SELECT l.user_id,u.name FROM tg_links l JOIN users u ON u.id=l.user_id "
                          "WHERE l.code=? AND l.expires>? AND u.is_director=1 AND u.active=1", (parts[1], time.time())).fetchone()
            if r:
                c.execute("UPDATE users SET telegram_chat_id=NULL WHERE telegram_chat_id=?", (cid,))
                c.execute("UPDATE users SET telegram_chat_id=? WHERE id=?", (cid, r["user_id"]))
                c.execute("DELETE FROM tg_links WHERE user_id=?", (r["user_id"],))
                reply = f"Đã liên kết với tài khoản {r['name']}. Bạn sẽ nhận nhắc lịch buổi sáng và tổng kết buổi tối ở đây."
        return tg_send(cid, reply)
    tg_send(cid, "Đây là bot nội bộ. Để liên kết, mở mục Hôm nay trong ứng dụng và bấm Liên kết Telegram.")


def tg_poll_loop():
    global TG_USER
    offset = 0
    while True:
        try:
            if TG_USER is None:
                TG_USER = tg_call("getMe", {}).get("username")
            for u in tg_call("getUpdates", {"offset": offset, "timeout": 25, "allowed_updates": ["message"]}, timeout=35):
                offset = u["update_id"] + 1
                try:
                    handle_update(u)
                except TgError as e:
                    print("Telegram (trả lời):", e)
        except TgError as e:
            print("Telegram:", e)
            time.sleep(10)
        except Exception as e:  # noqa
            print("Lỗi poll Telegram:", type(e).__name__)
            time.sleep(10)


def tick(now=None):
    """Chạy định kỳ: tạo/gửi bản nhắc sáng và tối, nhắc sự kiện. Không gửi trùng (UNIQUE theo ngày)."""
    now = now or vn_now()
    day = now.date().isoformat()
    with db() as c:
        d = director_row(c)
        if not d:
            return
        uid, chat, cfg = d["id"], d["telegram_chat_id"], get_cfg(c)
        tg_ok = bool(TG_TOKEN and chat)
        can_push = push_count(c, uid) > 0
        can_send = tg_ok or can_push
        for kind in ("morning", "evening"):
            at = dtime.fromisoformat(cfg[kind + "_at"])
            sched = datetime.combine(now.date(), at)
            if now < sched:
                continue
            row = c.execute("SELECT * FROM digests WHERE user_id=? AND kind=? AND day=?", (uid, kind, day)).fetchone()
            if row is None:
                if now > sched + timedelta(hours=6):
                    c.execute("INSERT OR IGNORE INTO digests(user_id,kind,day,status,created_at) VALUES(?,?,?,?,?)", (uid, kind, day, "skipped", time.time()))
                    continue
                text = brief_text(brief_sections(kind, brief_data(c, uid, day), day, now))
                c.execute("INSERT OR IGNORE INTO digests(user_id,kind,day,status,content,created_at) VALUES(?,?,?,?,?,?)",
                          (uid, kind, day, "pending", text, time.time()))
                row = c.execute("SELECT * FROM digests WHERE user_id=? AND kind=? AND day=?", (uid, kind, day)).fetchone()
            if row["status"] not in ("pending", "failed"):
                continue
            if not can_send:
                c.execute("UPDATE digests SET status='in_app' WHERE id=?", (row["id"],))
                continue
            if row["attempts"] >= 5 or time.time() - (row["last_attempt"] or 0) < RETRY_SECS:
                continue
            c.commit()  # nhả khoá ghi trước khi gọi mạng, để thao tác của người dùng không bị treo
            err, sent = "", False
            if tg_ok:
                try:
                    tg_send(chat, brief_html(row["content"]), as_html=True)
                    sent = True
                except TgError as e:
                    err = str(e)
            if can_push:
                first = next((ln for ln in row["content"].splitlines() if ln.strip()), "")
                if push_send(c, uid, "Nhắc sáng" if kind == "morning" else "Tổng kết tối", row["content"][len(first):].strip() or first, "/#/today"):
                    sent = True
                elif not err:
                    err = "Không gửi được thông báo thiết bị"
            if sent:
                c.execute("UPDATE digests SET status='sent',sent_at=?,last_attempt=?,attempts=attempts+1,last_error='' WHERE id=?",
                          (time.time(), time.time(), row["id"]))
            else:
                c.execute("UPDATE digests SET status='failed',last_attempt=?,attempts=attempts+1,last_error=? WHERE id=?",
                          (time.time(), err, row["id"]))
        sync_fin_events(c)
        for e in c.execute("SELECT * FROM events WHERE owner_id=? AND remind_min>0 AND reminded=0 AND done=0", (uid,)).fetchall():
            start = datetime.fromisoformat(e["start_at"])
            if now < start - timedelta(minutes=e["remind_min"]):
                continue
            if now > start + timedelta(minutes=5) or not can_send:
                c.execute("UPDATE events SET reminded=2 WHERE id=?", (e["id"],))
                continue
            c.commit()
            mins = max(int((start - now).total_seconds() // 60), 0)
            sent = False
            if tg_ok:
                try:
                    tg_send(chat, f"Sắp diễn ra ({'còn ' + str(mins) + ' phút' if mins else 'bây giờ'}): {e['start_at'][11:16]} {e['title']}")
                    sent = True
                except TgError:
                    pass
            if can_push and push_send(c, uid, e["title"], f"Sắp diễn ra ({'còn ' + str(mins) + ' phút' if mins else 'bây giờ'}) lúc {e['start_at'][11:16]}", "/#/calendar"):
                sent = True
            if sent:
                c.execute("UPDATE events SET reminded=1 WHERE id=?", (e["id"],))


PUSH_TITLES = {"result": "Task chờ duyệt", "extension": "Xin dời hạn", "help": "Cần hỗ trợ"}


def flush_pushes():
    """Đẩy về điện thoại các thông báo cần người duyệt xử lý. Mỗi thông báo chỉ thử một lần; Giám đốc nhận thêm qua Telegram."""
    with db() as c:
        rows = c.execute("SELECT n.*,u.active,u.is_director,u.role,u.telegram_chat_id chat FROM notifications n JOIN users u ON u.id=n.user_id "
                         "WHERE n.push_state=1 ORDER BY n.id LIMIT 50").fetchall()
        for n in rows:
            c.execute("UPDATE notifications SET push_state=0 WHERE id=?", (n["id"],))
            c.commit()  # đánh dấu trước khi gọi mạng: không gửi trùng, không giữ khoá ghi
            if not n["active"] or n["is_read"] or time.time() - n["created_at"] > 3600:
                continue
            title = PUSH_TITLES.get(n["kind"], "Inner Agency")
            if n["role"] in ("admin", "pm"):
                push_send(c, n["user_id"], title, n["text"], "/" + n["link"])
            if n["is_director"] and TG_TOKEN and n["chat"]:
                try:
                    tg_send(n["chat"], f"{title}: {n['text']}")
                except TgError:
                    pass


def scheduler_loop():
    while True:
        try:
            tick()
            flush_pushes()
        except Exception as e:  # noqa
            print("Lỗi bộ lập lịch:", type(e).__name__, e)
        time.sleep(20)


LOGO_MAX = 2 * 1024 * 1024
BRAND_DEFAULT = "Inner Agency"


def brand_info(c):
    m = {r["k"]: r["v"] for r in c.execute("SELECT k,v FROM meta WHERE k IN ('brand_name','brand_logo','brand_favicon','brand_ver')")}
    return {"name": m.get("brand_name") or BRAND_DEFAULT, "logo": bool(m.get("brand_logo")),
            "favicon": bool(m.get("brand_favicon")), "ver": m.get("brand_ver", "0")}


def sniff_image(data):
    """Nhận diện ảnh theo nội dung (không tin đuôi file). Cố ý không nhận SVG vì có thể chứa mã chạy được."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png", "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg", "image/jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif", "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "image/webp"
    return None


def meta_set(c, k, v):
    c.execute("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))


class H(BaseHTTPRequestHandler):
    server_version = "InnerAgency"

    def log_message(self, *a):
        pass

    def sec_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")

    def send_json(self, data, code=200, headers=()):
        """Chỉ ghi nhớ phản hồi; việc gửi thật diễn ra ở flush_json() sau khi mọi khối `with db()` đã commit.
        Nhờ vậy trình duyệt không thể hỏi lại và đọc phải dữ liệu cũ, và lỗi commit vẫn trả được lỗi 500."""
        self._pending = (code, tuple(headers), json.dumps(data).encode())

    def flush_json(self):
        pending, self._pending = getattr(self, "_pending", None), None
        if not pending:
            return
        code, headers, body = pending
        self.send_response(code)
        self.sec_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def clen(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise Err(400, "Content-Length không hợp lệ")
        if n < 0:
            raise Err(400, "Content-Length không hợp lệ")
        return n

    def body(self, limit=100_000):
        n = self.clen()
        if n > limit:
            raise Err(413, "Dữ liệu quá lớn")
        try:
            d = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            raise Err(400, "JSON không hợp lệ")
        if not isinstance(d, dict):
            raise Err(400, "JSON không hợp lệ")
        return d

    def token(self):
        c = SimpleCookie(self.headers.get("Cookie", ""))
        return c["sid"].value if "sid" in c else None

    def user(self):
        t = self.token()
        if not t:
            return None
        with db() as c:
            return c.execute(
                "SELECT u.id,u.name,u.email,u.role,u.is_director,u.title,u.avatar FROM sessions s JOIN users u ON u.id=s.user_id "
                "WHERE s.token=? AND s.expires>? AND u.active=1", (t, time.time())).fetchone()

    def need_user(self):
        u = self.user()
        if not u:
            raise Err(401, "Chưa đăng nhập")
        return u

    def check_origin(self):
        o = self.headers.get("Origin")
        if o and urlparse(o).netloc != self.headers.get("Host"):
            raise Err(403, "Origin không hợp lệ")

    def client_ip(self):
        if TRUST_PROXY and self.headers.get("X-Forwarded-For"):
            return self.headers["X-Forwarded-For"].split(",")[0].strip()
        return self.client_address[0]

    def throttle_check(self, key, limit=8, window=600):
        now = time.time()
        hits = [t for t in FAILS.get(key, []) if now - t < window]
        FAILS[key] = hits
        if len(hits) >= limit:
            raise Err(429, f"Thử sai quá nhiều lần. Hãy thử lại sau {int((window - (now - hits[0])) // 60) + 1} phút.")
        if len(FAILS) > 5000:
            for k in [k for k, v in FAILS.items() if not v or now - v[-1] > window]:
                FAILS.pop(k, None)

    def throttle_fail(self, key):
        FAILS.setdefault(key, []).append(time.time())

    def start_session(self, uid):
        t = secrets.token_urlsafe(32)
        with db() as c:
            c.execute("DELETE FROM sessions WHERE expires<?", (time.time(),))
            c.execute("INSERT INTO sessions VALUES(?,?,?)",
                      (t, uid, time.time() + SESSION_DAYS * 86400))
        return [("Set-Cookie",
                 f"sid={t}; HttpOnly; SameSite=Lax; Path=/; Max-Age={SESSION_DAYS*86400}" + ("; Secure" if COOKIE_SECURE else ""))]

    def do_OPTIONS(self):
        # chỉ form liên hệ công khai cần preflight CORS
        o = (self.headers.get("Origin") or "").rstrip("/")
        if urlparse(self.path).path == "/api/public/contact" and o in SITE_ORIGINS:
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", o)
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Max-Age", "600")
            self.send_header("Vary", "Origin")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def public_contact(self, method):
        """Form liên hệ từ website giới thiệu: tạo khách tiềm năng + báo cho Giám đốc. Công khai nên có giới hạn tần suất, bẫy bot và chỉ nhận từ trang web đã khai báo."""
        o = (self.headers.get("Origin") or "").rstrip("/")
        if method != "POST" or o not in SITE_ORIGINS:
            raise Err(403, "Không được phép")
        cors = [("Access-Control-Allow-Origin", o), ("Vary", "Origin")]
        tk = ("contact-ip", self.client_ip())
        self.throttle_check(tk, limit=5, window=3600)
        d = self.body(20_000)
        if str(d.get("website", "")).strip():  # ô ẩn chỉ bot mới điền: giả vờ thành công
            return self.send_json({"ok": True}, headers=cors)
        name = " ".join(str(d.get("name", "")).split())[:120]
        email = str(d.get("email", "")).strip()[:120]
        msg = str(d.get("message", "")).strip()[:3000]
        budget = " ".join(str(d.get("budget", "")).split())[:60]
        if not name or not msg or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise Err(400, "Cần họ tên, email hợp lệ và nội dung")
        self.throttle_fail(tk)
        note = f"Từ form website.\nNgân sách dự kiến: {budget or '—'}\n\n{msg}"
        with db() as c:
            now = time.time()
            c.execute("INSERT INTO clients(name,email,stage,source,need,note,next_contact,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                      (name, email, "prospect", "Website", msg[:1000], note[:2000], datetime.now(VN).date().isoformat(), now, now))
            for r in c.execute("SELECT id FROM users WHERE role='admin' AND active=1").fetchall():
                self.notify(c, r["id"], "lead", f"Khách mới từ website: {name} ({email})", "#/clients", push=True)
        return self.send_json({"ok": True}, headers=cors)

    def do_GET(self): self.route("GET")
    def do_POST(self): self.route("POST")
    def do_PATCH(self): self.route("PATCH")
    def do_PUT(self): self.route("PUT")
    def do_DELETE(self): self.route("DELETE")

    def route(self, method):
        path = urlparse(self.path).path
        self._pending = None
        try:
            if path == "/api/public/contact":
                self.public_contact(method)
                self.flush_json()
                return
            if method != "GET":
                self.check_origin()
            if not path.startswith("/api/"):
                if method == "GET" and path in ("/sw.js", "/manifest.webmanifest"):
                    return self.static_file(path)
                if method != "GET" or path not in ("/", ""):
                    raise Err(404, "Không tìm thấy")
                b = (ROOT / "index.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.sec_headers()
                self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                                 "style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
                                 "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
                self.end_headers()
                return self.wfile.write(b)
            if any(seg.isdigit() and len(seg) > 15 for seg in path.split("/")):
                raise Err(404, "Không tìm thấy")
            self.query = parse_qs(urlparse(self.path).query)
            self.api(method, path[5:].strip("/").split("/"))
        except Err as e:
            self.send_json({"error": e.msg}, e.code)
        except Exception as e:  # noqa
            print("Lỗi:", repr(e))
            self.send_json({"error": "Lỗi máy chủ"}, 500)
        self.flush_json()

    def static_file(self, path):
        b, ct = {"/sw.js": (SW_JS, "text/javascript; charset=utf-8"),
                 "/manifest.webmanifest": (MANIFEST, "application/manifest+json; charset=utf-8")}[path]
        b = b.encode()
        self.send_response(200)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-cache")
        self.sec_headers()
        self.end_headers()
        self.wfile.write(b)

    # ---- API
    def api(self, method, p):
        if p == ["me"] and method == "GET":
            u = self.user()
            with db() as c:
                n = c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
            return self.send_json({"user": dict(u) if u else None, "full": n >= MAX_USERS})

        if p == ["signup"] and method == "POST":
            d = self.body()
            name = str(d.get("name", "")).strip()[:60]
            email = str(d.get("email", "")).strip().lower()[:120]
            pw = str(d.get("password", ""))
            if not name or "@" not in email or len(pw) < 8:
                raise Err(400, "Cần tên, email hợp lệ và mật khẩu ≥ 8 ký tự")
            tk = ("signup", self.client_ip())
            self.throttle_check(tk)
            if not hmac.compare_digest(str(d.get("code", "")), team_code()):
                self.throttle_fail(tk)
                raise Err(403, "Mã công ty không đúng")
            salt = os.urandom(16)
            with db() as c:
                n = c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
                if n >= MAX_USERS:
                    raise Err(403, f"Đã đủ {MAX_USERS} tài khoản")
                try:
                    cur = c.execute("INSERT INTO users(name,email,salt,pw,role) VALUES(?,?,?,?,?)",
                                    (name, email, salt, hash_pw(pw, salt), "admin" if n == 0 else "staff"))
                except sqlite3.IntegrityError:
                    raise Err(409, "Email đã được đăng ký")
                uid = cur.lastrowid
                if n == 0:
                    c.execute("UPDATE users SET is_director=1 WHERE id=?", (uid,))
            return self.send_json({"ok": True}, headers=self.start_session(uid))

        if p == ["login"] and method == "POST":
            d = self.body()
            email = str(d.get("email", "")).strip().lower()
            tk, tk_ip = ("login", self.client_ip(), email), ("login-ip", self.client_ip())
            self.throttle_check(tk); self.throttle_check(tk_ip, limit=30)
            with db() as c:
                r = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            salt = r["salt"] if r else b"\0" * 16
            h = hash_pw(str(d.get("password", "")), salt)
            if not (r and hmac.compare_digest(h, r["pw"])):
                self.throttle_fail(tk); self.throttle_fail(tk_ip)
                raise Err(401, "Sai email hoặc mật khẩu")
            FAILS.pop(tk, None)
            if not r["active"]:
                raise Err(403, "Tài khoản đã bị khoá")
            return self.send_json({"ok": True}, headers=self.start_session(r["id"]))

        if p == ["logout"] and method == "POST":
            t = self.token()
            if t:
                with db() as c:
                    c.execute("DELETE FROM sessions WHERE token=?", (t,))
            return self.send_json({"ok": True}, headers=[("Set-Cookie", "sid=; Path=/; Max-Age=0")])

        if p == ["branding"] and method == "GET":  # công khai: trang đăng nhập cũng cần hiện tên và logo
            with db() as c:
                return self.send_json(brand_info(c))
        if p == ["branding", "logo"] and method == "GET":
            return self.send_logo()
        if p == ["branding", "favicon"] and method == "GET":
            return self.send_logo("brand_favicon")

        if p == ["ext", "report"] and method == "GET":
            return self.ext_report()
        if p == ["ext", "finance"] and method == "POST":
            return self.ext_add_finance()
        if p == ["ext", "task"] and method == "POST":
            return self.ext_edit_task()
        if p == ["ext", "record"] and method == "POST":
            return self.ext_record()
        if p == ["ext", "tasks"] and method == "POST":
            return self.ext_list_tasks()
        if p == ["ext", "client-file"] and method == "POST":
            return self.ext_client_file()
        if p == ["ext", "approve"] and method == "POST":
            return self.ext_approve()
        if p == ["ext", "events"] and method in ("POST", "GET"):
            return self.ext_add_event() if method == "POST" else self.ext_list_events()
        if len(p) == 3 and p[:2] == ["ext", "events"] and p[2].isdigit() and method in ("PATCH", "DELETE"):
            return self.ext_change_event(int(p[2]), method)

        me = self.need_user()
        if p == ["me", "password"] and method == "POST":
            return self.change_password(me, self.body())
        if p == ["me", "profile"] and method == "POST":
            d = self.body()
            name = str(d.get("name", "")).strip()[:60]
            if not name:
                raise Err(400, "Tên không được để trống")
            title = str(d["title"]).strip()[:60] if "title" in d else None
            with db() as c:
                if title is None:
                    c.execute("UPDATE users SET name=? WHERE id=?", (name, me["id"]))
                else:
                    c.execute("UPDATE users SET name=?,title=? WHERE id=?", (name, title, me["id"]))
            return self.send_json({"ok": True, "name": name, "title": title if title is not None else me["title"]})
        if p == ["me", "avatar"]:
            return self.my_avatar(me, method)
        if p[0] == "branding":
            return self.branding_admin(me, method, p)
        admin = me["role"] == "admin"

        if p == ["users"] and method == "GET":
            with db() as c:
                rows = c.execute("SELECT id,name,email,role,job_role,monthly_cost,active,is_director FROM users ORDER BY name").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                if not admin:
                    d.pop("monthly_cost"); d.pop("email"); d.pop("is_director")
                out.append(d)
            return self.send_json(out)

        if len(p) == 2 and p[0] == "users" and p[1].isdigit() and method == "PATCH":
            if not admin:
                raise Err(403, "Chỉ admin được sửa nhân sự")
            return self.patch_user(me, int(p[1]), self.body())

        if len(p) == 2 and p[0] == "users" and p[1].isdigit() and method == "DELETE":
            if not admin:
                raise Err(403, "Chỉ admin được xoá nhân sự")
            return self.delete_user(me, int(p[1]))

        if p == ["teamcode"] and method == "GET":
            if not admin:
                raise Err(403, "Chỉ admin")
            return self.send_json({"code": team_code(), "max": MAX_USERS})

        if p == ["team", "stats"] and method == "GET":
            if not admin:
                raise Err(403, "Chỉ admin được xem thống kê nhân sự")
            return self.send_json(self.team_stats())

        if p == ["finance", "summary"] and method == "GET":
            if not admin:
                raise Err(403, "Chỉ admin được xem tài chính")
            return self.send_json(self.finance_summary())

        if p == ["finance", "pnl"] and method == "GET":
            if not admin:
                raise Err(403, "Chỉ admin được xem tài chính")
            return self.send_json(self.finance_pnl())

        if p[0] == "director":
            return self.director(me, method, p)
        if p == ["projects", "renew"] and method == "POST":
            if me["role"] not in ("admin", "pm"):
                raise Err(403, "Chỉ Giám đốc và PM được tiếp tục dự án")
            return self.renew_projects(me, self.body())
        if len(p) == 3 and p[0] == "projects" and p[1].isdigit() and p[2] == "schedule" and method == "POST":
            if me["role"] != "admin":
                raise Err(403, "Chỉ admin được chia đợt thanh toán")
            return self.set_schedule(me, int(p[1]), self.body())
        if len(p) == 3 and p[0] == "tasks" and p[1].isdigit() and p[2] in ("approve", "reject") and method == "POST":
            return self.review_task(me, int(p[1]), p[2] == "approve", self.body())
        if len(p) == 3 and p[0] == "tasks" and p[1].isdigit() and p[2] in ("accept", "redo") and method == "POST":
            return self.review_result(me, int(p[1]), p[2] == "accept", self.body())
        if p == ["notifications"] and method == "GET":
            return self.list_notifications(me)
        if p == ["notifications", "read"] and method == "POST":
            return self.read_notifications(me, self.body())
        if len(p) == 3 and p[0] == "tasks" and p[1].isdigit() and p[2] == "extend" and method == "POST":
            return self.request_extension(me, int(p[1]), self.body())
        if len(p) == 3 and p[0] == "tasks" and p[1].isdigit() and p[2] == "help" and method == "POST":
            return self.ask_help(me, int(p[1]), self.body())
        if p == ["extensions"] and method == "GET":
            return self.list_extensions(me)
        if len(p) == 3 and p[0] == "extensions" and p[1].isdigit() and p[2] in ("approve", "reject") and method == "POST":
            return self.decide_extension(me, int(p[1]), p[2] == "approve", self.body())
        if p == ["goals"] and method == "GET":
            return self.list_goals(me)
        if p == ["goals"] and method in ("PUT", "POST"):
            return self.set_goal(me, self.body())
        if p == ["comments"] and method == "GET":
            return self.list_comments(me)
        if p == ["comments"] and method == "POST":
            return self.add_comment(me, self.body())
        if len(p) == 2 and p[0] == "comments" and p[1].isdigit() and method == "DELETE":
            return self.delete_comment(me, int(p[1]))
        if p == ["files"] and method == "GET":
            return self.list_files(me)
        if p == ["files"] and method == "POST":
            return self.upload(me)
        if len(p) == 2 and p[0] == "files" and p[1].isdigit() and method in ("GET", "DELETE"):
            return self.download(me, int(p[1])) if method == "GET" else self.delete_file(me, int(p[1]))
        if len(p) == 3 and p[0] == "files" and p[1].isdigit() and p[2] == "doc" and method == "PATCH":
            return self.edit_doc(me, int(p[1]))
        if p == ["activity"] and method == "GET":
            return self.activity(me)

        if p == ["clients", "import"] and method == "POST":
            if me["role"] not in T["clients"]["w"]:
                raise Err(403, "Bạn không có quyền nhập khách hàng")
            return self.send_json(self.import_clients(me, str(self.body(1_000_000).get("csv", ""))))

        if len(p) <= 2 and p[0] in T:
            if p == ["events"] and method == "GET":
                with db() as c:
                    sync_fin_events(c)
            return self.crud(me, method, p)
        raise Err(404, "Không tìm thấy")

    def drain(self, n):
        left = min(n, 3 * LOGO_MAX)
        while left > 0:
            chunk = self.rfile.read(min(left, 1 << 20))
            if not chunk:
                break
            left -= len(chunk)

    def send_logo(self, key="brand_logo"):
        with db() as c:
            r = c.execute("SELECT v FROM meta WHERE k=?", (key,)).fetchone()
        if not r:
            raise Err(404, "Chưa có logo")
        try:
            data = (UPLOADS / r["v"]).read_bytes()
        except OSError:
            raise Err(404, "Chưa có logo")
        kind = sniff_image(data)
        if not kind:
            raise Err(404, "Chưa có logo")
        self.send_response(200)
        self.send_header("Content-Type", kind[1])
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=3600")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; sandbox")
        self.end_headers()
        self.wfile.write(data)

    def ext_auth(self):
        """Kiểm tra khoá lịch (Bearer). Khoá chỉ cho thao tác trên sự kiện lịch của Giám đốc, không đụng dữ liệu nào khác."""
        if len(CAL_KEY) < 24:
            raise Err(404, "Không tìm thấy")
        tk = ("calkey", self.client_ip())
        self.throttle_check(tk, limit=8)
        auth = self.headers.get("Authorization", "")
        if not (auth.startswith("Bearer ") and hmac.compare_digest(auth[7:].strip().encode(), CAL_KEY.encode())):
            self.throttle_fail(tk)
            raise Err(401, "Khoá không đúng")

    def fin_auth(self):
        """Khoá ghi qua Telegram: thêm thu/chi và sửa hạn, trạng thái, link của task. Không xoá gì."""
        if len(FIN_KEY) < 24:
            raise Err(404, "Không tìm thấy")
        tk = ("finkey", self.client_ip())
        self.throttle_check(tk, limit=8)
        auth = self.headers.get("Authorization", "")
        if not (auth.startswith("Bearer ") and hmac.compare_digest(auth[7:].strip().encode(), FIN_KEY.encode())):
            self.throttle_fail(tk)
            raise Err(401, "Khoá không đúng")
    def ext_edit_task(self):
        """Sửa hạn / trạng thái / link của MỘT task, tìm theo tên. Không có confirm=true thì chỉ xem trước."""
        self.fin_auth()
        d = self.body()
        norm = lambda x: " ".join(unicodedata.normalize("NFC", str(x)).casefold().split())
        name, pname = norm(d.get("task") or ""), norm(d.get("project") or "")
        raw = {k: d[k] for k in ("due_date", "status", "link") if d.get(k)}
        if not name or not raw:
            raise Err(400, "Cần tên task và ít nhất một thay đổi (hạn, trạng thái, link)")
        if raw.get("status") not in (None, "doing", "done"):
            raise Err(400, "Trạng thái chỉ nhận doing hoặc done")
        with db() as c:
            dr = director_row(c)
            if not dr:
                raise Err(409, "Chưa có Giám đốc đang hoạt động")
            rows = [r for r in c.execute("SELECT t.*,p.name pname FROM tasks t JOIN projects p ON p.id=t.project_id WHERE t.approval='approved'")
                    if pname in norm(r["pname"])]
            hit = [r for r in rows if norm(r["title"]) == name] or [r for r in rows if name in norm(r["title"])]
            hit = [r for r in hit if r["status"] != "done"] or hit
            if len(hit) != 1:
                raise Err(400, "Có nhiều task khớp: " + "; ".join(f"{r['title']} ({r['pname']})" for r in hit[:8]) if hit else "Không tìm thấy task")
            old = dict(hit[0])
            v = clean(c, T["tasks"]["f"], raw, False)
            self.link_rule(v)
            changes = {k: [old[k], v[k]] for k in v if old[k] != v[k]}
            out = {"saved": False, "task": old["title"], "project": old["pname"], "changes": changes}
            now = time.time()
            if "status" in v:
                self.task_blocked(v, old, now)
            elif v.get("due_date") and old["start_date"] and old["start_date"] > v["due_date"]:
                raise Err(400, "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc")
            if not changes or d.get("confirm") is not True:
                return self.send_json(out)
            if "due_date" in changes:
                v["due_by"] = dr["id"]
            if "status" in changes:
                v["done_review"], v["review_note"] = "", ""
            v["updated_at"] = now
            c.execute(f"UPDATE tasks SET {','.join(k + '=?' for k in v)} WHERE id=?", (*v.values(), old["id"]))
            self.log_change(c, dr, "tasks", c.execute("SELECT * FROM tasks WHERE id=?", (old["id"],)).fetchone(), hit[0], "update")
        return self.send_json({**out, "saved": True})

    # trường được phép đặt qua khoá ghi; không có nhân sự, phân quyền, lương, và không có đường xoá
    EXT_FIELDS = {"task": ("tasks", ("project", "title", "due_date", "start_date", "assignee", "description", "priority", "task_type", "link")),
                  "project": ("projects", ("name", "client", "pm", "budget", "start_date", "end_date", "duration_type", "status", "description", "scope", "scope_types")),
                  "client": ("clients", ("name", "contact", "email", "phone", "note", "stage", "wait_reason", "lost_reason", "source", "need",
                                         "expected_value", "next_contact", "boss_name", "industry", "province", "address"))}

    def ext_record(self):
        """Tạo / sửa task, dự án, khách hàng, hoặc đánh dấu một khoản đã thu/đã chi. Không xoá. Không có confirm=true thì chỉ xem trước.
        {type: task|project|client|paid, name: tên bản ghi cần sửa (bỏ trống = tạo mới), fields: {...}, confirm}"""
        self.fin_auth()
        d = self.body()
        kind, fields = d.get("type"), d.get("fields")
        if kind not in (*self.EXT_FIELDS, "paid", "due") or not isinstance(fields, dict):
            raise Err(400, "Cần type (task, project, client, paid, due) và fields")
        norm = lambda x: " ".join(unicodedata.normalize("NFC", str(x)).casefold().split())
        name = norm(d.get("name") or "")

        def pick(rows, text, label, what):
            hit = [r for r in rows if norm(r[label]) == text] or [r for r in rows if text in norm(r[label])]
            if len(hit) != 1:
                raise Err(400, f"Có nhiều {what} khớp: " + "; ".join(r[label] for r in hit[:8]) if hit
                          else f"Không tìm thấy {what}. Đang có: " + "; ".join(r[label] for r in rows[:30]))
            return dict(hit[0])

        with db() as c:
            dr = director_row(c)
            if not dr:
                raise Err(409, "Chưa có Giám đốc đang hoạt động")
            me, old = dict(dr), None
            if kind in ("paid", "due"):
                tbl = "finance"
                day = fields.get("date") or vn_now().date().isoformat()
                rows = [dict(r) for r in c.execute(
                    "SELECT f.*, COALESCE(p.name,'') pname, COALESCE(cl.name,'') cname FROM finance f LEFT JOIN projects p ON p.id=f.project_id "
                    "LEFT JOIN clients cl ON cl.id=p.client_id WHERE f.status='planned' ORDER BY f.due_date")]
                for r in rows:
                    r["label"] = f"{'Thu' if r['kind'] == 'income' else 'Chi'} {int(r['amount']):,} {r['category']} {r['pname']} {r['cname']} (hạn {r['due_date']})"
                hit = [r for r in rows if name in norm(r["label"])
                       and (not fields.get("amount") or r["amount"] == fields["amount"]) and (not fields.get("kind") or r["kind"] == fields["kind"])]
                if len(hit) != 1:
                    raise Err(400, ("Có nhiều khoản khớp: " if hit else "Không tìm thấy khoản đang chờ. Đang chờ: ")
                              + "; ".join(r["label"] for r in (hit or rows)[:15]))
                old = hit[0]
                if kind == "paid":
                    data = {"status": "paid", "entry_date": day}
                    shown = {"khoản": old["label"], "status": ["planned", "paid"], "entry_date": day}
                else:  # chỉ dời hạn khoản chưa thu/chi, không đổi số tiền hay tình trạng
                    if not fields.get("due_date"):
                        raise Err(400, "Cần due_date (YYYY-MM-DD)")
                    data = {"due_date": fields["due_date"]}
                    shown = {"khoản": old["label"], "due_date": [old["due_date"], data["due_date"]]}
                clean(c, T[tbl]["f"], data, False)
                part = fields.get("paid_amount") if kind == "paid" else None
                if part is not None:  # thu/chi một phần: khoản cũ thành phần đã trả, phần còn lại vẫn chờ với hạn cũ
                    if type(part) is not int or not 0 < part < old["amount"]:
                        raise Err(400, "Số tiền trả một phần phải lớn hơn 0 và nhỏ hơn số tiền của khoản")
                    rest = old["amount"] - part
                    shown.update(amount=[old["amount"], part], còn_lại=rest)
                    if d.get("confirm") is True:
                        now = time.time()
                        cols = [k[1] for k in c.execute("PRAGMA table_info(finance)") if k[1] != "id"]
                        row = dict(c.execute("SELECT * FROM finance WHERE id=?", (old["id"],)).fetchone())
                        row.update(amount=rest, created_at=now, updated_at=now)
                        c.execute(f"INSERT INTO finance({','.join(cols)}) VALUES({','.join('?' * len(cols))})", [row[k] for k in cols])
                        c.execute("UPDATE finance SET amount=?,status='paid',entry_date=?,updated_at=? WHERE id=?", (part, day, now, old["id"]))
                        self.log(c, me, "finance", old["id"], "update", old["label"],
                                 {"project_id": old["project_id"], "amount": [old["amount"], part], "remaining": rest, "via": "telegram"})
                        return self.send_json({"saved": True, "type": kind, "changes": shown})
            else:
                tbl, allowed = self.EXT_FIELDS[kind]
                bad = [k for k in fields if k not in allowed]
                if bad:
                    raise Err(400, "Không được đặt qua đây: " + ", ".join(bad))
                data, shown = dict(fields), dict(fields)
                for key, col, sql, label, what in (
                        ("project", "project_id", "SELECT id,name FROM projects ORDER BY name", "name", "dự án"),
                        ("client", "client_id", "SELECT id,name FROM clients ORDER BY name", "name", "khách hàng"),
                        ("assignee", "assignee_id", "SELECT id,name FROM users WHERE active=1 ORDER BY name", "name", "nhân sự"),
                        ("pm", "pm_id", "SELECT id,name FROM users WHERE active=1 ORDER BY name", "name", "nhân sự")):
                    if key in data:
                        hit = pick(c.execute(sql).fetchall(), norm(data.pop(key)), label, what)
                        data[col], shown[key] = hit["id"], hit["name"]
                title = "title" if kind == "task" else "name"
                if name:
                    rows = c.execute(f"SELECT * FROM {tbl}" + (" WHERE status!='done' AND approval='approved'" if kind == "task" else "")).fetchall()
                    old = pick(rows, name, title, "mục")
                v = clean(c, T[tbl]["f"], data, old is None)
                if not data:
                    raise Err(400, "Không có gì để tạo hoặc sửa")
                if old is None:
                    if title not in data:
                        raise Err(400, "Cần tên")
                    twin = c.execute(f"SELECT {title}{',project_id' if kind == 'task' else ''} FROM {tbl}").fetchall()
                    if any(norm(r[title]) == norm(v[title]) and (kind != "task" or r["project_id"] == v["project_id"]) for r in twin):
                        raise Err(409, "Đã có mục cùng tên, không tạo thêm")
                if kind == "project":
                    if old is not None:  # các thay đổi này làm app tự bỏ khoản thu dự kiến hoặc số liệu đã chốt: chỉ làm trên web
                        if "budget" in v and v["budget"] < old["budget"]:
                            raise Err(400, "Giảm giá trị hợp đồng sẽ xoá bớt khoản thu dự kiến: làm trên web")
                        if old["status"] == "done" and v.get("status", "done") != "done":
                            raise Err(400, "Mở lại dự án đã hoàn thành: làm trên web")
                    self.project_rules(dict(v), old)
                if kind == "client":
                    self.client_rules(c, dict(v), old, old["id"] if old else None)
                if kind == "task":
                    self.link_rule(dict(v))
                if old is not None:
                    shown = {k: [old[k], v[k]] for k in v if old[k] != v[k]}
        target = old.get("title", old.get("name", "")) if old else ""
        if d.get("confirm") is not True:
            return self.send_json({"saved": False, "type": kind, "target": target, "changes": shown})
        # dùng đúng đường ghi của web để giữ mọi quy tắc, nhật ký, thông báo
        self.body = lambda *a: dict(data)
        try:
            return self.crud(me, "PATCH", [tbl, str(old["id"])]) if old else self.crud(me, "POST", [tbl])
        finally:
            del self.body

    def ext_list_tasks(self):
        """Liệt kê task của MỘT dự án (chỉ đọc). {project: tên, all: true để gồm cả task đã xong}"""
        self.fin_auth()
        d = self.body()
        norm = lambda x: " ".join(unicodedata.normalize("NFC", str(x)).casefold().split())
        name = norm(d.get("project") or "")
        with db() as c:
            rows = c.execute("SELECT id,name FROM projects ORDER BY name").fetchall()
            hit = [r for r in rows if norm(r["name"]) == name] or [r for r in rows if name and name in norm(r["name"])]
            if len(hit) != 1:
                raise Err(400, ("Có nhiều dự án khớp: " if hit else "Không tìm thấy dự án. Đang có: ") + "; ".join(r["name"] for r in (hit or rows)[:30]))
            tasks = [dict(r) for r in c.execute(
                "SELECT t.id,t.title,t.status,t.due_date,COALESCE(u.name,'') assignee FROM tasks t LEFT JOIN users u ON u.id=t.assignee_id "
                "WHERE t.project_id=? AND t.approval='approved' AND (? OR t.status!='done') ORDER BY t.status='done',t.due_date='',t.due_date,t.id",
                (hit[0]["id"], d.get("all") is True))]
        return self.send_json({"project": hit[0]["name"], "tasks": tasks})

    def ext_client_file(self):
        """Đính một file vào khách hàng (?client=tên&name=file). Chỉ thêm, không sửa hay xoá file."""
        self.fin_auth()
        norm = lambda x: " ".join(unicodedata.normalize("NFC", str(x)).casefold().split())
        name = norm(self.qs("client"))
        with db() as c:
            dr = director_row(c)
            if not dr:
                raise Err(409, "Chưa có Giám đốc đang hoạt động")
            rows = c.execute("SELECT id,name FROM clients ORDER BY name").fetchall()
        hit = [r for r in rows if norm(r["name"]) == name] or [r for r in rows if name and name in norm(r["name"])]
        if len(hit) != 1:
            raise Err(400, ("Có nhiều khách khớp: " if hit else "Không tìm thấy khách. Đang có: ") + "; ".join(r["name"] for r in (hit or rows)[:30]))
        self.query = {"client_id": [str(hit[0]["id"])], "name": [self.qs("name")]}
        return self.upload(dict(dr))

    def ext_approve(self):
        """Duyệt kết quả task đã "Báo xong". Không có confirm=true thì chỉ liệt kê. Khi xác nhận phải nêu đúng id đã xem,
        để task báo xong sau lúc xem không bị duyệt lẫn."""
        self.fin_auth()
        d = self.body()
        with db() as c:
            dr = director_row(c)
            if not dr:
                raise Err(409, "Chưa có Giám đốc đang hoạt động")
            rows = [dict(r) for r in c.execute(
                "SELECT t.id,t.title,p.name project,COALESCE(u.name,'') assignee,t.link FROM tasks t JOIN projects p ON p.id=t.project_id "
                "LEFT JOIN users u ON u.id=t.assignee_id WHERE t.done_review='pending' ORDER BY p.name,t.title")]
            if d.get("confirm") is not True:
                return self.send_json({"saved": False, "pending": rows})
            ids = d.get("ids")
            if not isinstance(ids, list) or not ids or not all(type(i) is int for i in ids):
                raise Err(400, "Cần danh sách id task đã xem")
            done = [self.apply_review(c, dict(dr), i, True, "")["title"] for i in dict.fromkeys(ids)]
        return self.send_json({"saved": True, "approved": done})

    def ext_add_finance(self):
        """Thêm MỘT khoản thu/chi bằng khoá riêng. Không có confirm=true thì chỉ trả bản nháp, không ghi. Không sửa, không xoá."""
        self.fin_auth()
        d = self.body()
        status = d.get("status") or "paid"
        if d.get("exp_type") in ("salary", "bonus"):
            raise Err(400, "Lương / thưởng cần chọn nhân viên: nhập trên web")
        day = d.get("date") or (vn_now().date().isoformat() if status == "paid" else "")
        if not day:
            raise Err(400, "Khoản chưa thu / chưa chi cần có ngày đến hạn")
        raw = {k: d[k] for k in ("kind", "amount", "category", "note", "exp_type") if k in d}
        raw.update(status=status, **{("entry_date" if status == "paid" else "due_date"): day})
        norm = lambda x: unicodedata.normalize("NFC", str(x)).strip().casefold()
        with db() as c:
            dr = director_row(c)
            if not dr:
                raise Err(409, "Chưa có Giám đốc đang hoạt động")
            name = norm(d.get("project") or "")
            pname = ""
            if name:
                rows = c.execute("SELECT id,name FROM projects ORDER BY name").fetchall()
                hit = [r for r in rows if norm(r["name"]) == name] or [r for r in rows if name in norm(r["name"])]
                if len(hit) != 1:
                    raise Err(400, ("Có nhiều dự án khớp: " + ", ".join(r["name"] for r in hit)) if hit
                              else "Không tìm thấy dự án. Đang có: " + ", ".join(r["name"] for r in rows))
                raw["project_id"], pname = hit[0]["id"], hit[0]["name"]
            v = clean(c, T["finance"]["f"], raw, True)
            if v["amount"] <= 0:
                raise Err(400, "Số tiền phải lớn hơn 0")
            self.fin_rules(v, None)
            ensure_auto(c)
            # khoản cùng loại, cùng số tiền trong tháng (hoặc đang chờ của cùng dự án): dễ là nhập trùng
            similar = [dict(r) for r in c.execute(
                "SELECT f.category,f.amount,f.status,CASE WHEN f.status='paid' THEN f.entry_date ELSE f.due_date END date,"
                "COALESCE(p.name,'') project FROM finance f LEFT JOIN projects p ON p.id=f.project_id WHERE f.kind=? AND f.amount=? "
                "AND (substr(CASE WHEN f.status='paid' THEN f.entry_date ELSE f.due_date END,1,7)=? OR (f.status='planned' AND f.project_id=?)) "
                "ORDER BY date LIMIT 5", (v["kind"], v["amount"], day[:7], v["project_id"]))]
            draft = {"kind": v["kind"], "amount": v["amount"], "status": v["status"], "date": day, "project": pname,
                     "category": v["category"], "note": v["note"], "exp_type": v["exp_type"]}
            if d.get("confirm") is not True:
                return self.send_json({"saved": False, "draft": draft, "similar": similar})
            same = ("kind", "amount", "status", "project_id", "category", "note", "entry_date", "due_date")
            if c.execute(f"SELECT 1 FROM finance WHERE {' AND '.join(k + ' IS ?' for k in same)} AND created_at>?",
                         (*[v[k] for k in same], time.time() - 600)).fetchone():
                raise Err(409, "Khoản y hệt vừa được ghi trong 10 phút qua, không ghi thêm")
            v["created_at"] = v["updated_at"] = time.time()
            cur = c.execute(f"INSERT INTO finance({','.join(v)}) VALUES({','.join('?' * len(v))})", tuple(v.values()))
            label = f"{'Thu' if v['kind'] == 'income' else 'Chi'} {int(v['amount']):,}"
            self.log(c, dr, "finance", cur.lastrowid, "create", label,
                     {"project_id": v["project_id"], "amount": v["amount"], "kind": v["kind"], "via": "telegram"})
        return self.send_json({"saved": True, "id": cur.lastrowid, "draft": draft, "similar": similar}, 201)

    def ext_report(self):
        """Số liệu tổng hợp chỉ đọc cho báo cáo công ty. Dùng khoá riêng REPORT_API_KEY; không trả email, điện thoại, ghi chú. Có khoản chi và lương trong tháng (theo yêu cầu Giám đốc)."""
        if len(REPORT_KEY) < 24:
            raise Err(404, "Không tìm thấy")
        tk = ("reportkey", self.client_ip())
        self.throttle_check(tk, limit=8)
        auth = self.headers.get("Authorization", "")
        if not (auth.startswith("Bearer ") and hmac.compare_digest(auth[7:].strip().encode(), REPORT_KEY.encode())):
            self.throttle_fail(tk)
            raise Err(401, "Khoá không đúng")
        today = vn_now().date().isoformat()
        month = today[:7]
        soon = (date.fromisoformat(today) + timedelta(days=3)).isoformat()
        with db() as c:
            def q(sql, *a):
                return [dict(r) for r in c.execute(sql, a)]

            def one(sql, *a):
                return c.execute(sql, a).fetchone()[0] or 0
            live = "t.approval='approved' AND t.status!='done'"
            tb = ("SELECT t.title,t.due_date,t.status,p.name project,u.name assignee,t.blocked_reason "
                  "FROM tasks t LEFT JOIN projects p ON p.id=t.project_id LEFT JOIN users u ON u.id=t.assignee_id WHERE ")
            fin = lambda kind, st, extra="", *a: one(f"SELECT SUM(amount) FROM finance WHERE kind=? AND status=? AND exp_type!='salary' {extra}", kind, st, *a)
            data = {
                "as_of": today,
                "team": {"active_members": one("SELECT COUNT(*) FROM users WHERE active=1")},
                "projects": {"by_status": {r["status"]: r["n"] for r in q("SELECT status,COUNT(*) n FROM projects GROUP BY status")},
                            "active": q("SELECT p.name,p.end_date,p.budget,(SELECT COUNT(*) FROM tasks t WHERE t.project_id=p.id AND t.approval='approved') tasks, "
                                        "(SELECT COUNT(*) FROM tasks t WHERE t.project_id=p.id AND t.approval='approved' AND t.status='done') done, "
                                        "(SELECT COUNT(*) FROM tasks t WHERE t.project_id=p.id AND " + live + " AND t.due_date!='' AND t.due_date<?) overdue "
                                        "FROM projects p WHERE p.status='active' ORDER BY p.name", today)},
                "tasks": {"by_status": {r["status"]: r["n"] for r in q("SELECT status,COUNT(*) n FROM tasks t WHERE t.approval='approved' GROUP BY status")},
                          "pending_approval": one("SELECT COUNT(*) FROM tasks WHERE approval='pending'"),
                          "overdue": q(tb + live + " AND t.due_date!='' AND t.due_date<? ORDER BY t.due_date LIMIT 30", today),
                          "blocked": q(tb + live + " AND t.status='blocked' ORDER BY t.blocked_since LIMIT 30"),
                          "due_soon": q(tb + live + " AND t.due_date>=? AND t.due_date<=? ORDER BY t.due_date LIMIT 30", today, soon),
                          "done_today": q("SELECT t.title,p.name project,u.name assignee FROM tasks t LEFT JOIN projects p ON p.id=t.project_id "
                                          "LEFT JOIN users u ON u.id=t.assignee_id WHERE t.approval='approved' AND t.status='done' AND t.completed_at>=? "
                                          "ORDER BY t.completed_at", datetime.fromisoformat(today).replace(tzinfo=VN).timestamp()),
                          "completed_this_month": one("SELECT COUNT(*) FROM tasks WHERE status='done' AND completed_at>=?",
                                                       datetime.fromisoformat(month + "-01").replace(tzinfo=VN).timestamp())},
                "hours_this_month": one("SELECT SUM(hours) FROM timesheets WHERE substr(work_date,1,7)=?", month),
                "clients": {"by_stage": {r["stage"]: {"count": r["n"], "expected_value": r["v"] or 0}
                                         for r in q("SELECT stage,COUNT(*) n,SUM(expected_value) v FROM clients GROUP BY stage")},
                            "follow_up_due": q("SELECT name,stage,next_contact FROM clients WHERE stage IN ('prospect','negotiating') AND next_contact!='' AND next_contact<=? ORDER BY next_contact LIMIT 20", today)},
                "finance": {"income_paid_total": fin("income", "paid"), "income_paid_this_month": fin("income", "paid", "AND substr(entry_date,1,7)=?", month),
                            "receivable": fin("income", "planned"), "receivable_overdue": fin("income", "planned", "AND due_date!='' AND due_date<?", today),
                            "expense_paid_total": fin("expense", "paid"), "expense_paid_this_month": fin("expense", "paid", "AND substr(entry_date,1,7)=?", month),
                            "payable": fin("expense", "planned"), "payable_overdue": fin("expense", "planned", "AND due_date!='' AND due_date<?", today)},
            }
            # từng khoản thu của tháng: đã thu theo ngày thu, chưa thu theo hạn (kèm khoản quá hạn từ trước)
            data["finance"]["income_items"] = q(
                "SELECT COALESCE(cl.name,'') client,COALESCE(p.name,'') project,f.category,f.amount,f.status,"
                "CASE WHEN f.status='paid' THEN f.entry_date ELSE f.due_date END date "
                "FROM finance f LEFT JOIN projects p ON p.id=f.project_id LEFT JOIN clients cl ON cl.id=p.client_id "
                "WHERE f.kind='income' AND ((f.status='paid' AND substr(f.entry_date,1,7)=?) OR "
                "(f.status='planned' AND f.due_date!='' AND (substr(f.due_date,1,7)=? OR f.due_date<?))) "
                "ORDER BY f.status,client,date", month, month, today)
            # khoản chi thuộc tháng (lương theo tháng làm việc) và khoản chưa trả đã quá hạn
            rows = c.execute("SELECT f.*,COALESCE(u.name,'') staff,COALESCE(p.name,'') project FROM finance f "
                             "LEFT JOIN users u ON u.id=f.staff_id LEFT JOIN projects p ON p.id=f.project_id WHERE f.kind='expense'").fetchall()
        data["finance"]["expense_items"] = [
            {"category": r["category"], "staff": r["staff"], "project": r["project"], "amount": r["amount"], "status": r["status"],
             "date": r["entry_date"] if r["status"] == "paid" else r["due_date"]}
            for r in rows if acc_month(r) == month or (r["status"] == "planned" and r["due_date"] and r["due_date"] < today)]
        data["finance"]["pnl_month"] = next(x for x in self.finance_pnl()["months"] if x["m"] == month)
        return self.send_json(data)

    def ext_add_event(self):
        """Thêm sự kiện vào lịch Giám đốc bằng khoá riêng (không phải đăng nhập)."""
        self.ext_auth()
        d = self.body()
        with db() as c:
            dr = director_row(c)
            if not dr:
                raise Err(409, "Chưa có Giám đốc đang hoạt động")
            v = clean(c, T["events"]["f"], d, True)
            self.event_rules(v, None)
            v["owner_id"] = dr["id"]
            v["created_at"] = v["updated_at"] = time.time()
            cur = c.execute(f"INSERT INTO events({','.join(v)}) VALUES({','.join('?' * len(v))})", tuple(v.values()))
            r = c.execute("SELECT id,title,start_at,end_at,note,remind_min,done FROM events WHERE id=?", (cur.lastrowid,)).fetchone()
        return self.send_json(dict(r), 201)

    def ext_list_events(self):
        """Liệt kê sự kiện lịch Giám đốc (để tìm id khi sửa/xoá). ?from=YYYY-MM-DD&to=YYYY-MM-DD, mặc định từ hôm nay, tối đa 50."""
        self.ext_auth()
        q = parse_qs(urlparse(self.path).query)
        frm = (q.get("from", [""])[0] or date.today().isoformat())[:10]
        to = (q.get("to", [""])[0] or "9999-12-31")[:10]
        with db() as c:
            dr = director_row(c)
            if not dr:
                raise Err(409, "Chưa có Giám đốc đang hoạt động")
            sync_fin_events(c)
            rows = c.execute("SELECT id,title,start_at,end_at,note,remind_min,done FROM events WHERE owner_id=? AND substr(start_at,1,10)>=? "
                             "AND substr(start_at,1,10)<=? ORDER BY start_at LIMIT 50", (dr["id"], frm, to)).fetchall()
        return self.send_json([dict(r) for r in rows])

    def ext_change_event(self, eid, method):
        """Sửa hoặc xoá một sự kiện lịch của Giám đốc bằng khoá lịch."""
        self.ext_auth()
        with db() as c:
            dr = director_row(c)
            if not dr:
                raise Err(409, "Chưa có Giám đốc đang hoạt động")
            r = c.execute("SELECT * FROM events WHERE id=? AND owner_id=?", (eid, dr["id"])).fetchone()
            if not r:
                raise Err(404, "Không tìm thấy sự kiện")
            if method == "DELETE":
                c.execute("DELETE FROM events WHERE id=?", (eid,))
                return self.send_json({"ok": True, "deleted": eid, "title": r["title"]})
            v = clean(c, T["events"]["f"], self.body(), False)
            if not v:
                raise Err(400, "Không có trường nào để sửa")
            self.event_rules(v, dict(r))
            v["updated_at"] = time.time()
            c.execute(f"UPDATE events SET {','.join(k + '=?' for k in v)} WHERE id=?", (*v.values(), eid))
            n = c.execute("SELECT id,title,start_at,end_at,note,remind_min,done FROM events WHERE id=?", (eid,)).fetchone()
        return self.send_json(dict(n))

    def my_avatar(self, me, method):
        if method == "GET":
            with db() as c:
                r = c.execute("SELECT avatar FROM users WHERE id=?", (me["id"],)).fetchone()
            try:
                data = (UPLOADS / r["avatar"]).read_bytes() if r and r["avatar"] else b""
            except OSError:
                data = b""
            kind = sniff_image(data)
            if not kind:
                raise Err(404, "Chưa có ảnh đại diện")
            self.send_response(200)
            self.send_header("Content-Type", kind[1])
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "private, max-age=3600")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; sandbox")
            self.end_headers()
            self.wfile.write(data)
            return
        if method == "POST":
            n = self.clen()
            if n <= 0:
                raise Err(400, "File rỗng")
            if n > LOGO_MAX:
                self.drain(n)
                raise Err(413, f"Ảnh quá lớn (tối đa {LOGO_MAX // 1048576} MB)")
            data = self.rfile.read(n)
            kind = sniff_image(data)
            if not kind:
                raise Err(400, "Chỉ nhận ảnh PNG, JPG, GIF hoặc WebP")
            stored = f"avatar-{me['id']}-{secrets.token_hex(8)}.{kind[0]}"
            (UPLOADS / stored).write_bytes(data)
            with db() as c:
                old = c.execute("SELECT avatar FROM users WHERE id=?", (me["id"],)).fetchone()
                c.execute("UPDATE users SET avatar=? WHERE id=?", (stored, me["id"]))
            if old and old["avatar"]:
                (UPLOADS / old["avatar"]).unlink(missing_ok=True)
            return self.send_json({"ok": True, "avatar": stored}, 201)
        if method == "DELETE":
            with db() as c:
                old = c.execute("SELECT avatar FROM users WHERE id=?", (me["id"],)).fetchone()
                c.execute("UPDATE users SET avatar='' WHERE id=?", (me["id"],))
            if old and old["avatar"]:
                (UPLOADS / old["avatar"]).unlink(missing_ok=True)
            return self.send_json({"ok": True})
        raise Err(404, "Không tìm thấy")

    def branding_admin(self, me, method, p):
        if me["role"] != "admin":
            raise Err(403, "Chỉ admin được sửa thông tin ứng dụng")
        if p == ["branding"] and method == "PATCH":
            name = str(self.body().get("name", "")).strip()[:60]
            if not name:
                raise Err(400, "Tên ứng dụng không được để trống")
            with db() as c:
                meta_set(c, "brand_name", name)
                return self.send_json(brand_info(c))
        if p == ["branding", "logo"] and method == "POST":
            n = self.clen()
            if n <= 0:
                raise Err(400, "File rỗng")
            if n > LOGO_MAX:
                self.drain(n)
                raise Err(413, f"Ảnh quá lớn (tối đa {LOGO_MAX // 1048576} MB)")
            data = self.rfile.read(n)
            kind = sniff_image(data)
            if not kind:
                raise Err(400, "Chỉ nhận ảnh PNG, JPG, GIF hoặc WebP")
            stored = f"brand-{secrets.token_hex(8)}.{kind[0]}"
            (UPLOADS / stored).write_bytes(data)
            with db() as c:
                old = c.execute("SELECT v FROM meta WHERE k='brand_logo'").fetchone()
                meta_set(c, "brand_logo", stored)
                meta_set(c, "brand_ver", str(int(time.time() * 1000)))
                info = brand_info(c)
            if old:
                (UPLOADS / old["v"]).unlink(missing_ok=True)
            return self.send_json(info, 201)
        if p == ["branding", "logo"] and method == "DELETE":
            with db() as c:
                old = c.execute("SELECT v FROM meta WHERE k='brand_logo'").fetchone()
                c.execute("DELETE FROM meta WHERE k='brand_logo'")
                meta_set(c, "brand_ver", str(int(time.time() * 1000)))
                info = brand_info(c)
            if old:
                (UPLOADS / old["v"]).unlink(missing_ok=True)
            return self.send_json(info)
        if p == ["branding", "favicon"] and method == "POST":
            n = self.clen()
            if n <= 0:
                raise Err(400, "File rỗng")
            if n > LOGO_MAX:
                self.drain(n)
                raise Err(413, f"Ảnh quá lớn (tối đa {LOGO_MAX // 1048576} MB)")
            data = self.rfile.read(n)
            kind = sniff_image(data)
            if not kind:
                raise Err(400, "Chỉ nhận ảnh PNG, JPG, GIF hoặc WebP")
            stored = f"favicon-{secrets.token_hex(8)}.{kind[0]}"
            (UPLOADS / stored).write_bytes(data)
            with db() as c:
                old = c.execute("SELECT v FROM meta WHERE k='brand_favicon'").fetchone()
                meta_set(c, "brand_favicon", stored)
                meta_set(c, "brand_ver", str(int(time.time() * 1000)))
                info = brand_info(c)
            if old:
                (UPLOADS / old["v"]).unlink(missing_ok=True)
            return self.send_json(info, 201)
        if p == ["branding", "favicon"] and method == "DELETE":
            with db() as c:
                old = c.execute("SELECT v FROM meta WHERE k='brand_favicon'").fetchone()
                c.execute("DELETE FROM meta WHERE k='brand_favicon'")
                meta_set(c, "brand_ver", str(int(time.time() * 1000)))
                info = brand_info(c)
            if old:
                (UPLOADS / old["v"]).unlink(missing_ok=True)
            return self.send_json(info)
        raise Err(404, "Không tìm thấy")

    def change_password(self, me, d):
        old, new = str(d.get("old", "")), str(d.get("new", ""))
        if len(new) < 8:
            raise Err(400, "Mật khẩu mới phải từ 8 ký tự")
        tk = ("pw", me["id"])
        self.throttle_check(tk, limit=6)
        with db() as c:
            r = c.execute("SELECT salt,pw FROM users WHERE id=?", (me["id"],)).fetchone()
            if not hmac.compare_digest(hash_pw(old, r["salt"]), r["pw"]):
                self.throttle_fail(tk)
                raise Err(403, "Mật khẩu hiện tại không đúng")
            salt = os.urandom(16)
            c.execute("UPDATE users SET salt=?,pw=? WHERE id=?", (salt, hash_pw(new, salt), me["id"]))
            c.execute("DELETE FROM sessions WHERE user_id=? AND token!=?", (me["id"], self.token()))
        return self.send_json({"ok": True})

    def delete_user(self, me, uid):
        with db() as c:
            r = c.execute("SELECT id,name,role,is_director,avatar FROM users WHERE id=?", (uid,)).fetchone()
            if not r:
                raise Err(404, "Không có người dùng này")
            if r["id"] == me["id"]:
                raise Err(400, "Không thể tự xoá tài khoản của mình")
            if r["role"] == "admin" or r["is_director"]:
                raise Err(400, "Không xoá tài khoản admin/Giám đốc. Hãy hạ cấp bậc xuống trước, hoặc bỏ tick Hoạt động")
            c.execute("DELETE FROM users WHERE id=?", (uid,))  # phiên, thông báo, mục tiêu… xoá theo; task/dự án giữ lại và bỏ người phụ trách
        if r["avatar"]:
            (UPLOADS / r["avatar"]).unlink(missing_ok=True)
        return self.send_json({"ok": True})

    def patch_user(self, me, uid, d):
        with db() as c:
            r = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
            if not r:
                raise Err(404, "Không có người dùng này")
            role = d.get("role", r["role"])
            active = int(bool(d.get("active", r["active"])))
            if role not in ROLES:
                raise Err(400, "Vai trò không hợp lệ")
            if r["role"] == "admin" and (role != "admin" or not active):
                others = c.execute("SELECT COUNT(*) n FROM users WHERE role='admin' AND active=1 AND id!=?",
                                   (uid,)).fetchone()["n"]
                if not others:
                    raise Err(400, "Phải còn ít nhất một admin đang hoạt động")
            name = str(d.get("name", r["name"])).strip()[:60]
            if not name:
                raise Err(400, "Tên không được để trống")
            allowed = H.JOB_ROLES[role]
            if "job_role" in d:
                job = str(d["job_role"] or "")
                if job and job not in allowed:
                    raise Err(400, "Vai trò này không thuộc cấp bậc đã chọn")
            else:
                job = r["job_role"] if r["job_role"] in allowed else ""  # đổi cấp bậc thì bỏ vai trò không còn hợp lệ
            cost = clean(c, {"monthly_cost": num()}, d, False).get("monthly_cost", r["monthly_cost"])
            if cost < 0:
                raise Err(400, "Chi phí cố định theo tháng không được âm")
            c.execute("UPDATE users SET name=?,role=?,active=?,monthly_cost=?,job_role=? WHERE id=?",
                      (name, role, active, cost, job, uid))
            make_dir = bool(d.get("is_director"))
            if make_dir and (role != "admin" or not active):
                raise Err(400, "Giám đốc phải là admin đang hoạt động")
            if make_dir:
                c.execute("UPDATE users SET is_director=0,telegram_chat_id=NULL WHERE id!=?", (uid,))
                c.execute("UPDATE users SET is_director=1 WHERE id=?", (uid,))
            elif r["is_director"] and (role != "admin" or not active):
                c.execute("UPDATE users SET is_director=0,telegram_chat_id=NULL WHERE id=?", (uid,))
                ensure_director(c)
            pw = d.get("password")
            if pw:
                if len(str(pw)) < 8:
                    raise Err(400, "Mật khẩu ≥ 8 ký tự")
                salt = os.urandom(16)
                c.execute("UPDATE users SET salt=?,pw=? WHERE id=?", (salt, hash_pw(str(pw), salt), uid))
            if pw or not active or role != r["role"]:
                c.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        return self.send_json({"ok": True})

    def director(self, me, method, p):
        sub = "/".join(p[1:])
        # thông báo trên thiết bị: Giám đốc và PM tự bật cho máy của mình; các mục còn lại chỉ Giám đốc
        own_push = (sub == "push" or sub.startswith("push/")) and me["role"] in ("admin", "pm")
        if not me["is_director"] and not own_push:
            raise Err(403, "Chỉ Giám đốc được dùng mục này")
        with db() as c:
            if sub == "info" and method == "GET":
                u = c.execute("SELECT telegram_chat_id FROM users WHERE id=?", (me["id"],)).fetchone()
                rows = c.execute("SELECT kind,day,status,last_error FROM digests WHERE user_id=? ORDER BY id DESC LIMIT 14", (me["id"],)).fetchall()
                return self.send_json({**get_cfg(c), "tg_configured": bool(TG_TOKEN), "bot": TG_USER, "poll": TG_POLL,
                                       "linked": bool(u["telegram_chat_id"]), "digests": [dict(r) for r in rows],
                                       "push_available": PUSH_OK, "push_devices": push_count(c, me["id"])})
            if sub == "push/info" and method == "GET":
                return self.send_json({"push_available": PUSH_OK, "push_devices": push_count(c, me["id"])})
            if sub == "push/key" and method == "GET":
                if not PUSH_OK:
                    raise Err(400, "Máy chủ chưa hỗ trợ thông báo đẩy (thiếu thư viện cryptography)")
                return self.send_json({"public_key": vapid_keys(c)[1]})
            if sub == "push/subscribe" and method == "POST":
                if not PUSH_OK:
                    raise Err(400, "Máy chủ chưa hỗ trợ thông báo đẩy (thiếu thư viện cryptography)")
                d = self.body()
                k = d.get("keys") if isinstance(d.get("keys"), dict) else {}
                ep, p256, au = str(d.get("endpoint", "")), str(k.get("p256dh", "")), str(k.get("auth", ""))
                try:
                    ok = push_endpoint_ok(ep) and len(b64d(p256)) == 65 and 8 <= len(b64d(au)) <= 32
                except Exception:  # noqa
                    ok = False
                if not ok:
                    raise Err(400, "Thông tin đăng ký thông báo không hợp lệ")
                if c.execute("SELECT COUNT(*) n FROM push_subs WHERE user_id=?", (me["id"],)).fetchone()["n"] >= 10:
                    raise Err(400, "Đã đăng ký tối đa 10 thiết bị. Hãy tắt bớt thiết bị cũ.")
                host = self.headers.get("Host", "")
                if host and not c.execute("SELECT 1 FROM meta WHERE k='vapid_sub'").fetchone() and not host.startswith(("localhost", "127.")):
                    c.execute("INSERT OR IGNORE INTO meta(k,v) VALUES('vapid_sub',?)", (f"https://{host.split(':')[0]}",))
                c.execute("INSERT INTO push_subs(user_id,endpoint,p256dh,auth,created_at) VALUES(?,?,?,?,?) "
                          "ON CONFLICT(endpoint) DO UPDATE SET user_id=excluded.user_id,p256dh=excluded.p256dh,auth=excluded.auth",
                          (me["id"], ep, p256, au, time.time()))
                return self.send_json({"ok": True, "devices": push_count(c, me["id"])})
            if sub == "push" and method == "DELETE":
                ep = str(self.body().get("endpoint", ""))
                c.execute("DELETE FROM push_subs WHERE user_id=? AND endpoint=?", (me["id"], ep))
                return self.send_json({"ok": True, "devices": push_count(c, me["id"])})
            if sub == "push/test" and method == "POST":
                if not push_count(c, me["id"]):
                    raise Err(400, "Chưa có thiết bị nào bật thông báo")
                if not push_send(c, me["id"], "Inner Agency", "Thông báo trên thiết bị hoạt động bình thường.", "/#/today"):
                    c.commit()  # giữ lại việc xoá thiết bị đã bị thu hồi dù trả lỗi
                    raise Err(502, "Gửi thông báo thất bại. Thử tắt rồi bật lại thông báo trên thiết bị.")
                return self.send_json({"ok": True})
            if sub == "settings" and method == "PATCH":
                d = self.body()
                for k in ("morning_at", "evening_at"):
                    if k in d:
                        v = str(d[k])
                        try:
                            dtime.fromisoformat(v)
                            ok = len(v) == 5
                        except ValueError:
                            ok = False
                        if not ok:
                            raise Err(400, "Giờ phải có dạng HH:MM, ví dụ 08:00")
                        c.execute("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))
                return self.send_json(get_cfg(c))
            if sub == "telegram/link" and method == "POST":
                if not TG_TOKEN:
                    raise Err(400, "Máy chủ chưa cấu hình TELEGRAM_BOT_TOKEN")
                code = secrets.token_hex(6)
                c.execute("DELETE FROM tg_links WHERE user_id=? OR expires<?", (me["id"], time.time()))
                c.execute("INSERT INTO tg_links VALUES(?,?,?)", (code, me["id"], time.time() + 900))
                return self.send_json({"code": code, "bot": TG_USER, "expires_in": 900,
                                       "url": f"https://t.me/{TG_USER}?start={code}" if TG_USER else None})
            if sub == "telegram/chatid" and method == "POST":
                cid = str(self.body().get("chat_id", "")).strip()
                if not (cid.isdigit() and 5 <= len(cid) <= 15):
                    raise Err(400, "Chat ID là dãy số (5–15 chữ số)")
                c.execute("UPDATE users SET telegram_chat_id=NULL WHERE telegram_chat_id=?", (cid,))
                c.execute("UPDATE users SET telegram_chat_id=? WHERE id=?", (cid, me["id"]))
                c.execute("DELETE FROM tg_links WHERE user_id=?", (me["id"],))
                return self.send_json({"ok": True})
            if sub == "telegram" and method == "DELETE":
                c.execute("UPDATE users SET telegram_chat_id=NULL WHERE id=?", (me["id"],))
                return self.send_json({"ok": True})
            if sub == "telegram/test" and method == "POST":
                chat = c.execute("SELECT telegram_chat_id FROM users WHERE id=?", (me["id"],)).fetchone()["telegram_chat_id"]
                if not TG_TOKEN or not chat:
                    raise Err(400, "Chưa liên kết Telegram")
                try:
                    tg_send(chat, "Kết nối Telegram hoạt động bình thường.")
                except TgError as e:
                    raise Err(502, f"Gửi Telegram thất bại: {e}")
                return self.send_json({"ok": True})
            if sub == "brief" and method == "GET":
                kind, day = self.qs("kind"), self.qs("day") or vn_now().date().isoformat()
                try:
                    date.fromisoformat(day)
                except ValueError:
                    raise Err(400, "Ngày không hợp lệ")
                if kind not in ("morning", "evening"):
                    raise Err(400, "kind phải là morning hoặc evening")
                return self.send_json(brief_sections(kind, brief_data(c, me["id"], day), day))
        raise Err(404, "Không tìm thấy")

    # ---- thu chi tự động: đợt thanh toán từ hợp đồng, điều chỉnh khi đổi giá trị, chốt số liệu
    @staticmethod
    def _contract_rows(c, pid):
        return c.execute("SELECT * FROM finance WHERE project_id=? AND source='contract' ORDER BY seq,id", (pid,)).fetchall()

    def _add_installment(self, c, me, pid, label, amount, due, seq):
        now = time.time()
        c.execute("INSERT INTO finance(project_id,kind,category,amount,entry_date,status,note,source,due_date,seq,created_at,updated_at) "
                  "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (pid, "income", label, amount, "", "planned", "Tự sinh từ giá trị hợp đồng", "contract", due, seq, now, now))

    def sync_contract(self, c, me, new, old):
        """Giữ các khoản thu theo hợp đồng khớp với giá trị hợp đồng; chốt/mở lại số liệu khi đổi trạng thái dự án."""
        pid, budget = new["id"], round(new["budget"])
        won = new["deal_status"] == "won"
        was_won = old is not None and old["deal_status"] == "won"
        if not won and was_won:  # chuyển khỏi "Đã chốt": bỏ các khoản thu dự kiến chưa thu (khoản đã thu vẫn giữ)
            c.execute("DELETE FROM finance WHERE project_id=? AND source='contract' AND status='planned'", (pid,))
            self.log(c, me, "finance", pid, "schedule", new["name"], {"project_id": pid, "reason": "Dự án chưa còn ở trạng thái Đã chốt: bỏ khoản thu dự kiến"})
        if won and (old is None or round(old["budget"]) != budget or not was_won):
            cur = self._contract_rows(c, pid)
            total = round(sum(r["amount"] for r in cur))
            if not cur:
                if budget > 0:
                    self._add_installment(c, me, pid, "Thanh toán 100%", budget, new["end_date"], 1)
                    self.log(c, me, "finance", pid, "schedule", new["name"], {"project_id": pid, "reason": "Tự sinh khoản thu từ giá trị hợp đồng", "to": budget})
            else:
                diff, planned = budget - total, [r for r in cur if r["status"] == "planned"]
                if diff > 0:
                    if planned:
                        c.execute("UPDATE finance SET amount=amount+?,updated_at=? WHERE id=?", (diff, time.time(), planned[-1]["id"]))
                    else:
                        self._add_installment(c, me, pid, "Phát sinh", diff, "", max(r["seq"] for r in cur) + 1)
                elif diff < 0:
                    need = -diff
                    for r in reversed(planned):
                        take = min(need, r["amount"])
                        if take >= r["amount"]:
                            c.execute("DELETE FROM finance WHERE id=?", (r["id"],))
                        else:
                            c.execute("UPDATE finance SET amount=amount-?,updated_at=? WHERE id=?", (take, time.time(), r["id"]))
                        need -= take
                        if need <= 0:
                            break
                if diff:
                    self.log(c, me, "finance", pid, "schedule", new["name"], {"project_id": pid, "reason": "Đổi giá trị hợp đồng", "from": total, "to": budget})
        if won and old is not None and old["end_date"] != new["end_date"]:  # đổi hạn dự án: các đợt thu chưa thu đang theo hạn cũ thì theo hạn mới
            c.execute("UPDATE finance SET due_date=?,updated_at=? WHERE project_id=? AND source='contract' AND status='planned' AND due_date=?",
                      (new["end_date"], time.time(), pid, old["end_date"]))
        was_done = old is not None and old["status"] == "done"
        if new["status"] == "done" and not was_done:
            self.snapshot(c, me, new)
        elif new["status"] != "done" and was_done:
            c.execute("DELETE FROM project_closings WHERE project_id=?", (pid,))
            self.log(c, me, "finance", pid, "reopen", new["name"], {"project_id": pid})

    @staticmethod
    def labor_span(c):
        """Khoảng thời gian tính chi phí nhân sự khi chọn "Tất cả": từ dữ liệu sớm nhất đến hôm nay (tối đa 36 tháng)."""
        today = vn_now().date()
        cand = [today]
        tz = f"'{VN.utcoffset(None).total_seconds() / 3600:+g} hours'"  # đổi mốc thời gian sang ngày theo giờ Việt Nam, không phải ngày UTC
        for q in ("SELECT MIN(entry_date) d FROM finance WHERE entry_date!=''", "SELECT MIN(work_date) d FROM timesheets",
                  f"SELECT date(MIN(created_at),'unixepoch',{tz}) d FROM tasks", f"SELECT date(MIN(created_at),'unixepoch',{tz}) d FROM projects"):
            d = c.execute(q).fetchone()["d"]
            if d:
                try:
                    cand.append(date.fromisoformat(d))
                except ValueError:
                    pass
        return max(min(cand), today - timedelta(days=1095)), today

    @staticmethod
    def salary_entries(c):
        out = {}
        for r in c.execute("SELECT * FROM finance WHERE exp_type='salary' AND staff_id IS NOT NULL"):
            m = acc_month(r)
            if m:
                out.setdefault((r["staff_id"], m), []).append((r["amount"], r["project_id"]))
        return out

    @classmethod
    def labor_window(cls, c, rng=None):
        """Khoảng tính chi phí nhân sự: đến hết tháng kế tiếp (chỉ tháng đã có khoản lương mới được tính trước)."""
        s_lo, today = cls.labor_span(c)
        end = date.fromisoformat(add_month(today.isoformat()[:7], 2) + "-01") - timedelta(days=1)
        first = min([s_lo] + [date.fromisoformat(m + "-01") for _, m in cls.salary_entries(c)])
        lo, hi = (date.fromisoformat(rng[0]), date.fromisoformat(rng[1])) if rng else (first, end)
        return max(lo, first), min(hi, end)

    @classmethod
    def labor_cost(cls, c, lo, hi):
        """Chi phí nhân sự theo THÁNG LÀM VIỆC. Tháng nào của người nào đã có khoản Trả lương thì lấy đúng số đó;
        chưa có thì lấy chi phí cố định theo tháng (tính theo tỷ lệ ngày, không tính tháng chưa tới).
        Phân bổ vào dự án theo số task đã hoàn thành của người đó trong tháng (không có task thì theo giờ làm;
        không có cả hai thì thành chi phí chung). legacy_* = phần lấy từ chi phí cố định (coi như đã chi)."""
        out = {"by_project": {}, "unalloc": 0.0, "by_user": {}, "total": 0.0, "by_user_project": {}, "legacy_by_project": {}}
        fixed = {r["id"]: r["monthly_cost"] for r in c.execute("SELECT id,monthly_cost FROM users WHERE active=1 AND monthly_cost>0")}
        sal = cls.salary_entries(c)
        s_lo, today = cls.labor_span(c)
        if lo > hi:
            return out
        y, m = lo.year, lo.month
        while (y, m) <= (hi.year, hi.month):
            first = date(y, m, 1)
            last = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
            ym = first.isoformat()[:7]
            f = max(0, (min(last, hi) - max(first, lo, s_lo)).days + 1) / last.day if ym <= today.isoformat()[:7] else 0
            a = datetime(y, m, 1, tzinfo=VN).timestamp()
            b = a + last.day * 86400
            for uid in set(fixed) | {u for u, sm in sal if sm == ym}:
                entries = sal.get((uid, ym))
                parts = entries or ([(fixed[uid] * f, None)] if f and uid in fixed else [])
                for cost, project in parts:
                    w = {project: 1} if project else {r["project_id"]: r["n"] for r in c.execute(
                        "SELECT project_id,COUNT(*) n FROM tasks WHERE assignee_id=? AND approval='approved' AND status='done' "
                        "AND completed_at>=? AND completed_at<? GROUP BY project_id", (uid, a, b))}
                    if not w:
                        w = {r["project_id"]: r["h"] for r in c.execute(
                            "SELECT project_id,SUM(hours) h FROM timesheets WHERE user_id=? AND work_date BETWEEN ? AND ? "
                            "GROUP BY project_id", (uid, first.isoformat(), last.isoformat()))}
                    tot = sum(w.values())
                    for pid, n in (w.items() if tot > 0 else [(None, 1)]):
                        share = cost * n / (tot if tot > 0 else 1)
                        if pid is None:
                            out["unalloc"] += share
                        else:
                            out["by_project"][pid] = out["by_project"].get(pid, 0) + share
                        if not entries:
                            out["legacy_by_project"][pid] = out["legacy_by_project"].get(pid, 0) + share
                        out["by_user_project"][(uid, pid)] = out["by_user_project"].get((uid, pid), 0) + share
                    out["by_user"][uid] = out["by_user"].get(uid, 0) + cost
                    out["total"] += cost
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        return out

    def snapshot(self, c, me, pr):
        pid = pr["id"]
        f = {(r["kind"], r["status"]): r["s"] for r in c.execute(
            "SELECT kind,status,SUM(amount) s FROM finance WHERE project_id=? AND exp_type!='salary' GROUP BY kind,status", (pid,))}
        lo, hi = self.labor_window(c)
        lab = {"cost": self.labor_cost(c, lo, hi)["by_project"].get(pid, 0),
               "h": c.execute("SELECT COALESCE(SUM(hours),0) h FROM timesheets WHERE project_id=?", (pid,)).fetchone()["h"]}
        vals = (pid, time.time(), pr["budget"], f.get(("income", "paid"), 0), f.get(("income", "planned"), 0),
                f.get(("expense", "paid"), 0), f.get(("expense", "planned"), 0), lab["cost"], lab["h"])
        c.execute("INSERT OR REPLACE INTO project_closings(project_id,closed_at,budget,income_paid,income_planned,"
                  "expense_paid,expense_planned,labor,hours) VALUES(?,?,?,?,?,?,?,?,?)", vals)
        self.log(c, me, "finance", pid, "close", pr["name"], {"project_id": pid, "income_paid": vals[3], "income_planned": vals[4]})

    def set_schedule(self, me, pid, d):
        items = d.get("installments")
        if not isinstance(items, list) or not 1 <= len(items) <= 24:
            raise Err(400, "Cần từ 1 đến 24 đợt thanh toán")
        with db() as c:
            pr = c.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
            if not pr:
                raise Err(404, "Không tìm thấy dự án")
            if pr["budget"] <= 0:
                raise Err(400, "Dự án chưa có giá trị hợp đồng. Nhập giá trị hợp đồng trước.")
            cur = self._contract_rows(c, pid)
            paid = sum(r["amount"] for r in cur if r["status"] == "paid")
            norm = []
            for i, it in enumerate(items, 1):
                if not isinstance(it, dict):
                    raise Err(400, "Đợt thanh toán không hợp lệ")
                spec = {"label": txt(80), "amount": num(True), "due_date": dt()}
                v = clean(c, spec, it, True)
                v["amount"] = round(v["amount"])
                if v["amount"] <= 0:
                    raise Err(400, f"Đợt {i}: số tiền phải lớn hơn 0")
                norm.append(v)
            remain, total = round(pr["budget"] - paid), sum(v["amount"] for v in norm)
            if total != remain:
                raise Err(400, f"Tổng các đợt ({money_vn(total)}) khác phần hợp đồng còn lại ({money_vn(remain)})")
            c.execute("DELETE FROM finance WHERE project_id=? AND source='contract' AND status='planned'", (pid,))
            base = max([r["seq"] for r in cur if r["status"] == "paid"] or [0])
            for i, v in enumerate(norm, 1):
                self._add_installment(c, me, pid, v["label"] or f"Đợt {i}", v["amount"], v["due_date"], base + i)
            self.log(c, me, "finance", pid, "schedule", pr["name"], {"project_id": pid, "reason": "Chia đợt thanh toán", "count": len(norm), "to": round(pr["budget"])})
        return self.send_json({"ok": True, "count": len(norm)})

    def renew_projects(self, me, d):
        """Ký tiếp dự án cũ: kéo hạn, cộng tiền ký tiếp vào tổng thu, thêm khoản thu dự kiến mới; khoản cũ giữ nguyên hạn."""
        items = d.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= 50 or not all(isinstance(i, dict) for i in items):
            raise Err(400, "Chọn ít nhất một dự án")
        try:
            end = date.fromisoformat(str(d.get("end_date")))
        except ValueError:
            raise Err(400, "Ngày kết thúc mới không hợp lệ")
        with db() as c:  # lỗi ở bất kỳ dự án nào thì huỷ cả lượt
            for it in items:
                pr = c.execute("SELECT * FROM projects WHERE id=?", (it.get("id"),)).fetchone()
                if not pr:
                    raise Err(404, "Không tìm thấy dự án")
                if pr["deal_status"] != "won":
                    raise Err(400, f"{pr['name']}: chỉ tiếp tục được dự án đã chốt")
                if not pr["end_date"] or end.isoformat() <= pr["end_date"]:
                    raise Err(400, f"{pr['name']}: hạn mới phải sau hạn cũ")
                if it.get("_ver") != pr["updated_at"]:
                    raise Err(409, f"{pr['name']}: dự án vừa được thay đổi, hãy tải lại trang")
                amount = clean(c, {"amount": num(True)}, it, True)["amount"]
                amount = round(amount)
                if amount <= 0:
                    raise Err(400, f"{pr['name']}: số tiền ký tiếp phải lớn hơn 0")
                seq = max([r["seq"] for r in self._contract_rows(c, pr["id"])] or [0]) + 1
                c.execute("UPDATE projects SET end_date=?,budget=budget+?,status='active',updated_at=? WHERE id=?",
                          (end.isoformat(), amount, time.time(), pr["id"]))
                self._add_installment(c, me, pr["id"], f"Ký tiếp {end.month}/{end.year}", amount, end.isoformat(), seq)
                new = c.execute("SELECT * FROM projects WHERE id=?", (pr["id"],)).fetchone()
                self.log_change(c, me, "projects", new, pr, "update")
                if pr["status"] == "done":  # mở lại dự án: bỏ số liệu đã chốt, sẽ chốt lại khi hoàn thành
                    c.execute("DELETE FROM project_closings WHERE project_id=?", (pr["id"],))
                    self.log(c, me, "finance", pr["id"], "reopen", pr["name"], {"project_id": pr["id"]})
        return self.send_json({"ok": True, "count": len(items)})

    def period(self):
        """Khoảng thời gian ?from=YYYY-MM-DD&to=YYYY-MM-DD (cả hai ngày đều tính); không có thì lấy mọi thời gian."""
        f, t = self.qs("from"), self.qs("to")
        if not f and not t:
            return None
        try:
            a, b = date.fromisoformat(f), date.fromisoformat(t)
        except ValueError:
            raise Err(400, "Khoảng thời gian không hợp lệ")
        if a > b or (b - a).days > 3700:
            raise Err(400, "Khoảng thời gian không hợp lệ")
        return a.isoformat(), b.isoformat()

    def team_stats(self):
        rng = self.period()
        with db() as c:
            where, args = (" WHERE t.work_date BETWEEN ? AND ?", rng) if rng else ("", ())
            hours = {r["user_id"]: r for r in c.execute(
                "SELECT t.user_id,SUM(t.hours) h FROM timesheets t" + where + " GROUP BY t.user_id", args)}
            lo, hi = self.labor_window(c, rng)
            lcost = self.labor_cost(c, lo, hi)["by_user"]
            w2, a2 = "", ()
            if rng:
                lo = datetime.fromisoformat(rng[0]).replace(tzinfo=VN).timestamp()
                hi = datetime.fromisoformat(rng[1]).replace(tzinfo=VN).timestamp() + 86400
                w2, a2 = " AND completed_at>=? AND completed_at<?", (lo, hi)
            done = {r["assignee_id"]: r["n"] for r in c.execute(
                "SELECT assignee_id,COUNT(*) n FROM tasks WHERE approval='approved' AND status='done' "
                "AND assignee_id IS NOT NULL" + w2 + " GROUP BY assignee_id", a2)}
            opened = {r["assignee_id"]: r["n"] for r in c.execute(
                "SELECT assignee_id,COUNT(*) n FROM tasks WHERE approval='approved' AND status!='done' "
                "AND assignee_id IS NOT NULL GROUP BY assignee_id")}
            users = [r["id"] for r in c.execute("SELECT id FROM users")]
        return [{"user_id": u, "hours": (hours[u]["h"] if u in hours else 0) or 0, "cost": lcost.get(u, 0),
                 "tasks_done": done.get(u, 0), "tasks_open": opened.get(u, 0)} for u in users]

    def finance_summary(self):
        rng = self.period()
        with db() as c:
            ensure_auto(c)
            # Kỳ: khoản đã thu/chi tính theo ngày thực tế, khoản dự kiến theo hạn; giờ làm theo ngày ghi giờ
            fw, fa = ((" AND ((status='paid' AND entry_date BETWEEN ? AND ?) OR "
                       "(status='planned' AND due_date!='' AND due_date BETWEEN ? AND ?))"), (*rng, *rng)) if rng else ("", ())
            lw, la = (" WHERE t.work_date BETWEEN ? AND ?", rng) if rng else ("", ())
            fin = c.execute("SELECT project_id,kind,status,SUM(amount) s FROM finance WHERE exp_type!='salary'" + fw +
                            " GROUP BY project_id,kind,status", fa).fetchall()
            lab = c.execute("SELECT t.project_id,SUM(t.hours) hours FROM timesheets t" + lw + " GROUP BY t.project_id", la).fetchall()
            lo, hi = self.labor_window(c, rng)
            lc = self.labor_cost(c, lo, hi)
            span_lo, span_hi = self.labor_span(c)
            tot_month = c.execute("SELECT COALESCE(SUM(monthly_cost),0) s FROM users WHERE active=1 AND monthly_cost>0").fetchone()["s"]
            lm, (yy, mm) = [], (span_lo.year, span_lo.month)
            start = c.execute("SELECT for_month FROM auto_log WHERE key='start'").fetchone()["for_month"]
            while (yy, mm) <= (span_hi.year, span_hi.month):  # tiền lương đã chi ngoài sổ: chỉ các tháng trước khi có khoản tự tạo
                lm.append({"m": f"{yy}-{mm:02d}", "s": tot_month if f"{yy}-{mm:02d}" < start else 0})
                yy, mm = (yy + 1, 1) if mm == 12 else (yy, mm + 1)
            sal = c.execute("SELECT project_id,SUM(amount) s FROM finance WHERE exp_type='salary' AND status='paid'" +
                            (" AND entry_date BETWEEN ? AND ?" if rng else "") + " GROUP BY project_id", rng or ()).fetchall()
            mon = c.execute("SELECT substr(entry_date,1,7) m,kind,SUM(amount) s FROM finance "
                            "WHERE status='paid' AND entry_date!='' AND exp_type!='salary' GROUP BY m,kind ORDER BY m").fetchall()
            projs = c.execute("SELECT id FROM projects").fetchall()
            today = vn_now().date().isoformat()
            con = c.execute("SELECT project_id,SUM(amount) s FROM finance WHERE source='contract' AND project_id IS NOT NULL GROUP BY project_id").fetchall()
            late = c.execute("SELECT project_id,SUM(amount) s FROM finance WHERE kind='income' AND status='planned' "
                             "AND due_date!='' AND due_date<? GROUP BY project_id", (today,)).fetchall()
            closings = [dict(r) for r in c.execute("SELECT * FROM project_closings")]
        zero = dict(income_paid=0, income_planned=0, expense_paid=0, expense_planned=0, labor=0, labor_cash=0, hours=0, contract_total=0, overdue_income=0)
        rows = {r["id"]: dict(zero) for r in projs}
        rows[None] = dict(zero)
        for r in fin:
            rows.setdefault(r["project_id"], rows[None].copy())[f"{r['kind']}_{r['status']}"] = r["s"]
        for r in lab:
            rows[r["project_id"]]["hours"] = r["hours"] or 0
        for pid, cost in lc["by_project"].items():
            rows.setdefault(pid, dict(zero))["labor"] = cost
        rows[None]["labor"] = rows[None].get("labor", 0) + lc["unalloc"]
        for pid, cost in lc["legacy_by_project"].items():
            rows.setdefault(pid, dict(zero))["labor_cash"] = cost
        for r in sal:  # tiền lương thực chi (dòng tiền), khác với giá vốn theo tháng làm việc
            rows.setdefault(r["project_id"], dict(zero))["labor_cash"] += r["s"] or 0
        for r in con:
            rows.setdefault(r["project_id"], dict(zero))["contract_total"] = r["s"] or 0
        for r in late:
            rows.setdefault(r["project_id"], dict(zero))["overdue_income"] = r["s"] or 0
        return {"by_project": [dict(project_id=k, **v) for k, v in rows.items()],
                "months": [dict(r) for r in mon], "labor_months": [dict(r) for r in lm],
                "labor_detail": [{"user_id": k[0], "project_id": k[1], "cost": v} for k, v in lc["by_user_project"].items()], "today": today, "closings": closings,
                "period": {"from": rng[0], "to": rng[1]} if rng else None}

    def finance_pnl(self):
        """12 tháng: A. lãi lỗ theo tháng phát sinh; B. dòng tiền theo ngày tiền ra/vào (chưa trả thì theo hạn)."""
        year = self.qs("year") or vn_now().date().isoformat()[:4]
        if not (year.isdigit() and 2000 <= int(year) <= 2100):
            raise Err(400, "Năm không hợp lệ")
        keys = ("revenue", "cogs", "fixed", "other", "fin", "cash_in", "cash_out")
        months = {f"{year}-{i:02d}": dict.fromkeys(keys, 0) for i in range(1, 13)}
        with db() as c:
            ensure_auto(c)
            for r in c.execute("SELECT * FROM finance").fetchall():
                income = r["kind"] == "income"
                cash = (r["entry_date"] if r["status"] == "paid" else r["due_date"])[:7]
                if cash in months:
                    months[cash]["cash_in" if income else "cash_out"] += r["amount"]
                if income:  # đã thu thì tính theo ngày thu thật, chưa thu theo hạn (khớp khối Dòng tiền)
                    k, m = "revenue", cash
                elif r["exp_type"] == "salary":
                    continue  # nằm trong giá vốn
                else:
                    k = "fin" if r["exp_type"] in ("interest", "tax") else "fixed" if r["recurring_id"] else "other"
                    m = acc_month(r)
                if m in months:
                    months[m][k] += r["amount"]
            start = c.execute("SELECT for_month FROM auto_log WHERE key='start'").fetchone()["for_month"]
            for m, row in months.items():
                lo, hi = self.labor_window(c, (m + "-01", month_day(m, 31)))
                lc = self.labor_cost(c, lo, hi)
                row["cogs"] = lc["total"]
                if m < start:
                    row["cash_out"] += sum(lc["legacy_by_project"].values())
        return {"year": int(year), "months": [dict(m=m, **v, profit=v["revenue"] - v["cogs"] - v["fixed"] - v["other"] - v["fin"],
                                                   net=v["cash_in"] - v["cash_out"]) for m, v in months.items()]}

    LOGGED = {"clients": "client", "projects": "project", "tasks": "task", "finance": "finance"}

    @staticmethod
    def log(c, me, entity, eid, action, label="", detail=None, project_id=None):
        """Nhật ký chỉ-thêm (timeline + lịch sử thay đổi). Không có API sửa/xoá."""
        c.execute("INSERT INTO activity(entity,entity_id,project_id,user_id,action,label,detail,created_at) "
                  "VALUES(?,?,?,?,?,?,?,?)", (entity, eid, project_id, me["id"], action, (label or "")[:200],
                                              json.dumps(detail or {}, ensure_ascii=False), time.time()))

    def log_change(self, c, me, tbl, new, old, action):
        label = {"clients": lambda r: r["name"], "projects": lambda r: r["name"], "tasks": lambda r: r["title"],
                 "finance": lambda r: f"{'Thu' if r['kind'] == 'income' else 'Chi'} {int(r['amount']):,}"}[tbl](new)
        pid = new["id"] if tbl == "projects" else new["project_id"] if tbl == "tasks" else None
        detail = None
        if action == "update":
            keys = list(T[tbl]["f"]) + (["approval"] if tbl == "tasks" else [])
            detail = {k: [old[k], new[k]] for k in keys if old[k] != new[k]}
            if not detail:
                return
        elif action == "create" and tbl == "finance":
            detail = {"project_id": new["project_id"], "amount": new["amount"], "kind": new["kind"]}
        self.log(c, me, self.LOGGED[tbl], new["id"], action, label, detail, pid)

    @staticmethod
    def doc_rules(v):
        """Thông tin nhập của văn bản phải là một đối tượng JSON."""
        if "data" in v:
            try:
                ok = isinstance(json.loads(v["data"] or "{}"), dict)
            except ValueError:
                ok = False
            if not ok:
                raise Err(400, "Dữ liệu văn bản không hợp lệ")

    def crud(self, me, method, p):
        tbl, spec = p[0], T[p[0]]["f"]
        role = me["role"]
        if tbl == "finance" and role != "admin":
            raise Err(403, "Chỉ admin được xem tài chính")
        if tbl == "events" and not me["is_director"]:
            raise Err(403, "Lịch cá nhân chỉ dành cho Giám đốc")
        if tbl == "clients" and role == "staff" and method == "GET" and len(p) == 1:
            # Nhân viên chỉ thấy tên khách đã chốt hoặc khách có dự án (để biết dự án của ai), không thấy dữ liệu pipeline.
            with db() as c:
                rows = c.execute("SELECT id,name FROM clients WHERE stage='won' OR id IN (SELECT client_id FROM projects WHERE client_id IS NOT NULL) ORDER BY name").fetchall()
            return self.send_json([dict(r) for r in rows])
        if "r" in T[tbl] and role not in T[tbl]["r"]:
            raise Err(403, "Bạn không có quyền xem mục này")
        if method == "GET" and len(p) == 1:
            q, args = f"SELECT * FROM {tbl}", ()
            if tbl == "timesheets" and role == "staff":
                q, args = q + " WHERE user_id=?", (me["id"],)
            if tbl == "tasks" and role == "staff":
                q, args = q + " WHERE approval='approved' OR created_by=?", (me["id"],)
            hide_money = tbl == "projects" and role == "staff"
            if tbl == "events":
                q, args = q + " WHERE owner_id=?", (me["id"],)
            with db() as c:
                if tbl == "finance":
                    ensure_auto(c)
                rows = c.execute(f"{q} ORDER BY {T[tbl]['order']}", args).fetchall()
            return self.send_json([{**dict(r), "budget": 0} if hide_money else dict(r) for r in rows])

        now = time.time()
        if method == "POST" and len(p) == 1:
            # Nhân viên được tạo task (chờ duyệt); các bảng khác theo quyền ghi.
            if role not in T[tbl]["w"] and tbl != "tasks":
                raise Err(403, "Bạn không có quyền thực hiện")
            d = self.body()
            with db() as c:
                v = clean(c, spec, d, True)
                if tbl == "timesheets":
                    v["user_id"] = me["id"]
                    if not 0 < v["hours"] <= 24:
                        raise Err(400, "Số giờ phải trong khoảng 0–24")
                    self.check_task_project(c, v)
                if tbl == "client_contacts":
                    v["user_id"] = me["id"]
                if tbl == "documents":
                    self.doc_rules(v)
                    v["created_by"] = me["id"]
                if tbl == "events":
                    self.event_rules(v, None)
                    v["owner_id"] = me["id"]
                if tbl == "projects":
                    self.project_rules(v, None)
                if tbl == "tasks":
                    self.link_rule(v)
                    self.checklist_rule(v)
                if tbl == "finance":
                    self.fin_rules(v, None)
                    self.month_rule(v)
                if tbl == "recurring":
                    self.recurring_rules(v, None)
                    v["start_month"] = vn_now().date().isoformat()[:7]
                if tbl == "clients":
                    if not v.get("owner_id"):
                        v["owner_id"] = me["id"]
                    self.client_rules(c, v, None, None)
                if tbl == "tasks":
                    if role == "staff":
                        v.update(assignee_id=me["id"], status="doing", blocked_reason="", approval="approved", approved_by=me["id"])  # nhân viên tự tạo: tự duyệt, tự nhận làm
                    else:
                        v.update(approval="approved", approved_by=me["id"])
                    self.task_blocked(v, None, now)
                    v["created_by"] = me["id"]
                    v["due_by"] = me["id"] if v.get("due_date") else None
                v["created_at"] = v["updated_at"] = now
                cols = ",".join(v)
                cur = c.execute(f"INSERT INTO {tbl}({cols}) VALUES({','.join('?'*len(v))})", tuple(v.values()))
                r = c.execute(f"SELECT * FROM {tbl} WHERE id=?", (cur.lastrowid,)).fetchone()
                if tbl in self.LOGGED:
                    self.log_change(c, me, tbl, r, None, "create")
                if tbl == "tasks" and r["assignee_id"] and r["assignee_id"] != me["id"] and r["approval"] == "approved":
                    self.notify(c, r["assignee_id"], "assigned", f"{me['name']} giao việc cho bạn: {r['title']}", "#/tasks")
                if tbl == "projects":
                    self.sync_contract(c, me, r, None)
                    self.sync_scope_tasks(c, me, r, None)
            return self.send_json(dict(r), 201)

        if len(p) == 2 and p[1].isdigit() and method in ("PATCH", "DELETE"):
            rid = int(p[1])
            with db() as c:
                r = c.execute(f"SELECT * FROM {tbl} WHERE id=?", (rid,)).fetchone()
                if not r:
                    raise Err(404, "Không tìm thấy bản ghi")
                allowed_keys, resubmit = None, False
                if tbl == "events" and r["owner_id"] != me["id"]:
                    raise Err(404, "Không tìm thấy bản ghi")
                if tbl == "timesheets":
                    if r["user_id"] != me["id"] and role != "admin":
                        raise Err(403, "Chỉ sửa được giờ làm của chính bạn")
                elif tbl == "tasks" and role == "staff":
                    if method == "DELETE":
                        raise Err(403, "Nhân viên không được xoá task")
                    if r["created_by"] == me["id"] and r["approval"] in ("pending", "rejected"):
                        allowed_keys, resubmit = {"title", "description", "priority", "due_date", "start_date", "task_type", "link", "checklist"}, r["approval"] == "rejected"
                    elif r["assignee_id"] == me["id"] and r["approval"] == "approved":
                        allowed_keys = {"status", "blocked_reason", "link", "checklist", "task_type", "priority", "start_date"}
                        if not r["due_date"] or r["due_by"] == me["id"]:  # hạn chưa có hoặc do chính mình đặt thì sửa được; hạn người khác đặt thì phải "Xin dời hạn"
                            allowed_keys.add("due_date")
                    else:
                        raise Err(403, "Bạn chỉ cập nhật được task được giao cho mình hoặc task bạn đề xuất")
                elif role not in T[tbl]["w"]:
                    raise Err(403, "Bạn không có quyền thực hiện")
                if tbl in ("projects", "clients") and method == "DELETE" and role != "admin":
                    raise Err(403, "Chỉ admin được xoá")
                if method == "DELETE":
                    files = []
                    if tbl == "tasks":
                        files = c.execute("SELECT stored FROM attachments WHERE task_id=?", (rid,)).fetchall()
                    elif tbl == "projects":
                        files = c.execute("SELECT stored FROM attachments WHERE project_id=? OR task_id IN "
                                          "(SELECT id FROM tasks WHERE project_id=?)", (rid, rid)).fetchall()
                    elif tbl == "clients":
                        files = c.execute("SELECT stored FROM attachments WHERE client_id=?", (rid,)).fetchall()
                    if tbl == "projects":  # khoản thu hợp đồng chưa thu thì bỏ; khoản đã thu giữ lại trong sổ
                        c.execute("DELETE FROM finance WHERE project_id=? AND source='contract' AND status='planned'", (rid,))
                    c.execute(f"DELETE FROM {tbl} WHERE id=?", (rid,))
                    if tbl in self.LOGGED:
                        self.log_change(c, me, tbl, r, None, "delete")
                    for f in files:
                        with contextlib.suppress(OSError):
                            (UPLOADS / f["stored"]).unlink()
                    return self.send_json({"ok": True})
                d = self.body()
                ver = d.pop("_ver", None)
                try:
                    stale = ver is not None and "updated_at" in r.keys() and abs(float(ver) - r["updated_at"]) > 1e-6
                except (TypeError, ValueError):
                    raise Err(400, "_ver không hợp lệ")
                if stale:
                    raise Err(409, "Mục này vừa được người khác sửa. Đóng hộp thoại, mở lại để xem bản mới nhất rồi sửa tiếp.")
                if allowed_keys is not None:
                    d = {k: v for k, v in d.items() if k in allowed_keys}
                v = clean(c, spec, d, False)
                if tbl == "timesheets":
                    merged = {**dict(r), **v}
                    if not 0 < merged["hours"] <= 24:
                        raise Err(400, "Số giờ phải trong khoảng 0–24")
                    self.check_task_project(c, merged)
                if tbl == "clients":
                    self.client_rules(c, v, dict(r), rid)
                if tbl == "documents":
                    self.doc_rules(v)
                if tbl == "events":
                    self.event_rules(v, dict(r))
                if tbl == "projects":
                    self.project_rules(v, dict(r))
                if tbl == "finance":
                    self.fin_rules(v, dict(r))
                    self.month_rule(v)
                if tbl == "recurring":
                    self.recurring_rules(v, dict(r))
                if tbl == "tasks":
                    self.link_rule(v)
                    self.checklist_rule(v)
                    self.task_blocked(v, dict(r), now)
                    if "due_date" in v and v["due_date"] != r["due_date"]:
                        v["due_by"] = me["id"]
                    if v.get("status") == "done" and r["status"] != "done":
                        if role == "staff":  # nhân viên báo xong: bắt buộc có link sản phẩm, chờ Giám đốc/PM duyệt
                            if not (v.get("link", r["link"]) or "").strip():
                                raise Err(400, "Cần dán link sản phẩm trước khi báo xong")
                            v["done_review"], v["review_note"] = "pending", ""
                        else:
                            v["done_review"], v["review_note"] = "", ""
                    elif v.get("status") and v["status"] != "done":
                        v["done_review"] = ""
                        if r["done_review"] != "rejected":
                            v["review_note"] = ""
                    if resubmit:
                        v.update(approval="pending", reject_reason="", approved_by=None)
                if not v:
                    return self.send_json(dict(r))
                v["updated_at"] = now
                sets = ",".join(f"{k}=?" for k in v)
                c.execute(f"UPDATE {tbl} SET {sets} WHERE id=?", (*v.values(), rid))
                new = c.execute(f"SELECT * FROM {tbl} WHERE id=?", (rid,)).fetchone()
                if tbl in self.LOGGED:
                    self.log_change(c, me, tbl, new, r, "update")
                if tbl == "tasks" and new["assignee_id"] and new["assignee_id"] != r["assignee_id"] and new["assignee_id"] != me["id"] and new["approval"] == "approved":
                    self.notify(c, new["assignee_id"], "assigned", f"{me['name']} giao việc cho bạn: {new['title']}", "#/tasks")
                if tbl == "tasks" and new["done_review"] == "pending" and r["done_review"] != "pending":
                    for uid in self.reviewers(c, new["project_id"], me["id"]):
                        self.notify(c, uid, "result", f"{me['name']} báo xong: {new['title']}. Vào kiểm tra link và duyệt", "#/", push=True)
                if tbl == "projects":
                    self.sync_contract(c, me, new, r)
                    self.sync_scope_tasks(c, me, new, r)
            return self.send_json(dict(new))
        raise Err(404, "Không tìm thấy")

    def sync_scope_tasks(self, c, me, project, old):
        """Mỗi dòng MỚI trong Scope of work thành một task đã gắn hạng mục. Không sửa hay xoá task đã có;
        dòng đã có từ trước (kể cả chỉ đổi số thứ tự) không tạo lại, nên task đã xoá không tự sống lại."""
        def key(line):
            return " ".join(re.sub(r"^\d+[.)]?\s+", "", line.strip()).split()).lower()

        seen = {key(x) for x in (old["scope"] if old else "").split("\n")}
        seen |= {key(r["scope_item"]) for r in c.execute("SELECT scope_item FROM tasks WHERE project_id=?", (project["id"],))}
        for line in (x.strip() for x in project["scope"].split("\n")):
            k = key(line)
            if not k or re.match(r"#\s", line) or k in seen:
                continue
            seen.add(k)
            now = time.time()
            v = {"project_id": project["id"], "title": re.sub(r"^(\d+[.)]?|[-*•+])\s+", "", line)[:200], "scope_item": line[:300],
                 "approval": "approved", "approved_by": me["id"], "created_by": me["id"], "created_at": now, "updated_at": now}
            self.task_blocked(v, None, now)
            cur = c.execute(f"INSERT INTO tasks({','.join(v)}) VALUES({','.join('?'*len(v))})", tuple(v.values()))
            self.log_change(c, me, "tasks", c.execute("SELECT * FROM tasks WHERE id=?", (cur.lastrowid,)).fetchone(), None, "create")

    # ---- duyệt task, bình luận, file, nhật ký
    def qs(self, k):
        return (self.query.get(k) or [""])[0]

    @staticmethod
    def task_visible(c, me, tid):
        t = c.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        if not t or (me["role"] == "staff" and t["approval"] != "approved" and t["created_by"] != me["id"]):
            raise Err(404, "Không tìm thấy task")
        return t

    def review_task(self, me, tid, approve, d):
        reason = str(d.get("reason", "")).strip()[:500]
        if not approve and not reason:
            raise Err(400, "Cần ghi lý do từ chối")
        with db() as c:
            t = c.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
            if not t:
                raise Err(404, "Không tìm thấy task")
            if t["approval"] != "pending":
                raise Err(400, "Task này không ở trạng thái chờ duyệt")
            pr = c.execute("SELECT pm_id FROM projects WHERE id=?", (t["project_id"],)).fetchone()
            ok = me["role"] == "admin" or (me["role"] == "pm" and pr and pr["pm_id"] == me["id"])
            if not ok:
                raise Err(403, "Chỉ Giám đốc hoặc PM của dự án này được duyệt")
            if t["created_by"] == me["id"]:
                raise Err(403, "Không được tự duyệt task của mình")
            c.execute("UPDATE tasks SET approval=?,approved_by=?,reject_reason=?,updated_at=? WHERE id=?",
                      ("approved" if approve else "rejected", me["id"], "" if approve else reason, time.time(), tid))
            self.log(c, me, "task", tid, "approve" if approve else "reject", t["title"],
                     {} if approve else {"reason": reason}, t["project_id"])
            if t["created_by"]:
                self.notify(c, t["created_by"], "review", (f"{me['name']} đã duyệt task bạn đề xuất: {t['title']}" if approve else f"{me['name']} từ chối task bạn đề xuất: {t['title']} ({reason})"), "#/")
            r = c.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        return self.send_json(dict(r))

    def review_result(self, me, tid, accept, d):
        note = str(d.get("note", "")).strip()[:500]
        if not accept and not note:
            raise Err(400, "Cần ghi lý do yêu cầu sửa")
        with db() as c:
            r = self.apply_review(c, me, tid, accept, note)
        return self.send_json(r)

    def apply_review(self, c, me, tid, accept, note):
        t = c.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        if not t:
            raise Err(404, "Không tìm thấy task")
        if t["done_review"] != "pending":
            raise Err(400, "Task này không ở trạng thái chờ duyệt kết quả")
        pr = c.execute("SELECT pm_id FROM projects WHERE id=?", (t["project_id"],)).fetchone()
        if not (me["role"] == "admin" or (me["role"] == "pm" and pr and pr["pm_id"] == me["id"])):
            raise Err(403, "Chỉ Giám đốc hoặc PM của dự án này được duyệt kết quả")
        now = time.time()
        if accept:
            c.execute("UPDATE tasks SET done_review='approved',review_note=?,updated_at=? WHERE id=?", (note, now, tid))
        else:
            c.execute("UPDATE tasks SET status='doing',completed_at=NULL,done_review='rejected',review_note=?,updated_at=? WHERE id=?", (note, now, tid))
        self.log(c, me, "task", tid, "result_ok" if accept else "result_redo", t["title"], {} if accept else {"reason": note}, t["project_id"])
        if t["assignee_id"] and t["assignee_id"] != me["id"]:
            self.notify(c, t["assignee_id"], "result", (f"{me['name']} đã duyệt kết quả: {t['title']}" if accept else f"{me['name']} yêu cầu sửa: {t['title']} ({note})"), "#/tasks")
        r = c.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        return dict(r)

    # ---- thông báo, xin dời hạn, gọi hỗ trợ, mục tiêu tháng
    def list_notifications(self, me):
        with db() as c:
            rows = c.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 40", (me["id"],)).fetchall()
            unread = c.execute("SELECT COUNT(*) n FROM notifications WHERE user_id=? AND is_read=0", (me["id"],)).fetchone()["n"]
        return self.send_json({"items": [dict(r) for r in rows], "unread": unread})

    def read_notifications(self, me, d):
        with db() as c:
            ids = d.get("ids")
            if d.get("all"):
                c.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (me["id"],))
            elif isinstance(ids, list) and ids and all(isinstance(i, int) and not isinstance(i, bool) for i in ids[:200]):
                c.executemany("UPDATE notifications SET is_read=1 WHERE user_id=? AND id=?", [(me["id"], i) for i in ids[:200]])
            else:
                raise Err(400, "Cần ids hoặc all")
        return self.send_json({"ok": True})

    @staticmethod
    def reviewers(c, project_id, exclude):
        """Người duyệt: mọi admin đang hoạt động và PM của dự án."""
        ids = {r["id"] for r in c.execute("SELECT id FROM users WHERE role='admin' AND active=1")}
        pr = c.execute("SELECT pm_id FROM projects WHERE id=?", (project_id,)).fetchone()
        if pr and pr["pm_id"]:
            ids.add(pr["pm_id"])
        ids.discard(exclude)
        return ids

    def own_task(self, c, me, tid):
        t = c.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        if not t or t["approval"] != "approved":
            raise Err(404, "Không tìm thấy task")
        if t["assignee_id"] != me["id"] and me["role"] == "staff":
            raise Err(403, "Chỉ người được giao mới thực hiện được")
        return t

    def request_extension(self, me, tid, d):
        new_date, reason = str(d.get("new_date", "")).strip(), str(d.get("reason", "")).strip()[:500]
        try:
            nd = date.fromisoformat(new_date)
        except ValueError:
            raise Err(400, "Ngày hạn mới không hợp lệ")
        if not reason:
            raise Err(400, "Cần ghi lý do xin dời hạn")
        with db() as c:
            t = self.own_task(c, me, tid)
            if t["status"] == "done":
                raise Err(400, "Task đã xong, không cần dời hạn")
            if t["due_date"] and nd <= date.fromisoformat(t["due_date"]):
                raise Err(400, "Hạn mới phải sau hạn hiện tại")
            if c.execute("SELECT 1 FROM extensions WHERE task_id=? AND status='pending'", (tid,)).fetchone():
                raise Err(409, "Task này đã có yêu cầu dời hạn đang chờ duyệt")
            cur = c.execute("INSERT INTO extensions(task_id,user_id,old_date,new_date,reason,created_at) VALUES(?,?,?,?,?,?)",
                            (tid, me["id"], t["due_date"], nd.isoformat(), reason, time.time()))
            self.log(c, me, "task", tid, "extend_request", t["title"], {"from": t["due_date"], "to": nd.isoformat(), "reason": reason}, t["project_id"])
            for uid in self.reviewers(c, t["project_id"], me["id"]):
                self.notify(c, uid, "extension", f"{me['name']} xin dời hạn “{t['title']}” sang {nd.strftime('%d/%m/%Y')}: {reason[:80]}", "#/", push=True)
            r = c.execute("SELECT * FROM extensions WHERE id=?", (cur.lastrowid,)).fetchone()
        return self.send_json(dict(r), 201)

    def list_extensions(self, me):
        with db() as c:
            q = ("SELECT e.*,t.title task_title,t.project_id,u.name user_name FROM extensions e JOIN tasks t ON t.id=e.task_id "
                 "JOIN users u ON u.id=e.user_id")
            if me["role"] == "staff":
                rows = c.execute(q + " WHERE e.user_id=? ORDER BY e.id DESC LIMIT 50", (me["id"],)).fetchall()
            elif me["role"] == "admin":
                rows = c.execute(q + " ORDER BY (e.status='pending') DESC, e.id DESC LIMIT 100").fetchall()
            else:
                rows = c.execute(q + " JOIN projects p ON p.id=t.project_id WHERE p.pm_id=? OR e.user_id=? ORDER BY (e.status='pending') DESC, e.id DESC LIMIT 100",
                                 (me["id"], me["id"])).fetchall()
        return self.send_json([dict(r) for r in rows])

    def decide_extension(self, me, eid, approve, d):
        note = str(d.get("note", "")).strip()[:500]
        if not approve and not note:
            raise Err(400, "Cần ghi lý do từ chối")
        with db() as c:
            e = c.execute("SELECT * FROM extensions WHERE id=?", (eid,)).fetchone()
            if not e:
                raise Err(404, "Không tìm thấy yêu cầu")
            if e["status"] != "pending":
                raise Err(400, "Yêu cầu này đã được xử lý")
            t = c.execute("SELECT * FROM tasks WHERE id=?", (e["task_id"],)).fetchone()
            pr = c.execute("SELECT pm_id FROM projects WHERE id=?", (t["project_id"],)).fetchone()
            if not (me["role"] == "admin" or (me["role"] == "pm" and pr and pr["pm_id"] == me["id"])):
                raise Err(403, "Chỉ Giám đốc hoặc PM của dự án này được duyệt")
            if e["user_id"] == me["id"]:
                raise Err(403, "Không được tự duyệt yêu cầu của mình")
            now = time.time()
            c.execute("UPDATE extensions SET status=?,decided_by=?,decision_note=?,decided_at=? WHERE id=?",
                      ("approved" if approve else "rejected", me["id"], note, now, eid))
            if approve:
                c.execute("UPDATE tasks SET due_date=?,due_by=?,updated_at=? WHERE id=?", (e["new_date"], me["id"], now, t["id"]))
            self.log(c, me, "task", t["id"], "extend_" + ("approve" if approve else "reject"), t["title"],
                     {"from": e["old_date"], "to": e["new_date"], **({} if approve else {"reason": note})}, t["project_id"])
            nd = date.fromisoformat(e["new_date"]).strftime("%d/%m/%Y")
            self.notify(c, e["user_id"], "extension", (f"{me['name']} đã đồng ý dời hạn “{t['title']}” sang {nd}" if approve else f"{me['name']} từ chối dời hạn “{t['title']}”: {note}"), "#/tasks")
            r = c.execute("SELECT * FROM extensions WHERE id=?", (eid,)).fetchone()
        return self.send_json(dict(r))

    def ask_help(self, me, tid, d):
        msg = str(d.get("message", "")).strip()[:300]
        if not msg:
            raise Err(400, "Cần ghi nội dung cần hỗ trợ")
        with db() as c:
            t = self.own_task(c, me, tid)
            to = d.get("to_user_id")
            if to is not None:
                if isinstance(to, bool) or not isinstance(to, int) or not c.execute("SELECT 1 FROM users WHERE id=? AND active=1", (to,)).fetchone():
                    raise Err(400, "Người nhận không hợp lệ")
                targets = {to}
            else:
                targets = self.reviewers(c, t["project_id"], me["id"])
                pr = c.execute("SELECT pm_id FROM projects WHERE id=?", (t["project_id"],)).fetchone()
                if pr and pr["pm_id"]:  # ưu tiên PM của dự án; không có PM thì báo Giám đốc
                    targets = {pr["pm_id"]} - {me["id"]} or targets
            targets.discard(me["id"])
            if not targets:
                raise Err(400, "Không có ai để gửi yêu cầu hỗ trợ")
            names = ", ".join(r["name"] for r in c.execute(f"SELECT name FROM users WHERE id IN ({','.join('?' * len(targets))})", tuple(targets)))
            body = f"[Cần hỗ trợ] {msg} (gửi: {names})"
            c.execute("INSERT INTO comments(task_id,user_id,body,mentions,created_at) VALUES(?,?,?,?,?)", (tid, me["id"], body, json.dumps(sorted(targets)), time.time()))
            self.log(c, me, "task", tid, "help", t["title"], {"snippet": msg[:120]}, t["project_id"])
            for uid in targets:
                self.notify(c, uid, "help", f"{me['name']} cần hỗ trợ ở “{t['title']}”: {msg[:100]}", "#/tasks", push=True)
        return self.send_json({"ok": True, "sent_to": sorted(targets)}, 201)

    @staticmethod
    def _month(v):
        v = str(v or "")
        try:
            datetime.strptime(v, "%Y-%m")
        except ValueError:
            raise Err(400, "Tháng phải có dạng YYYY-MM")
        return v

    def list_goals(self, me):
        month = self._month(self.qs("month") or vn_now().strftime("%Y-%m"))
        with db() as c:
            if me["role"] == "staff":
                rows = c.execute("SELECT * FROM goals WHERE month=? AND user_id=?", (month, me["id"])).fetchall()
            else:
                rows = c.execute("SELECT * FROM goals WHERE month=?", (month,)).fetchall()
        return self.send_json([dict(r) for r in rows])

    def set_goal(self, me, d):
        if me["role"] == "staff":
            raise Err(403, "Chỉ Giám đốc hoặc POD đặt mục tiêu")
        month = self._month(d.get("month"))
        uid, tt, ot = d.get("user_id"), d.get("tasks_target", 0), d.get("ontime_target", 0)
        for x in (uid, tt, ot):
            if isinstance(x, bool) or not isinstance(x, int):
                raise Err(400, "Dữ liệu mục tiêu không hợp lệ")
        if not 0 <= tt <= 1000 or not 0 <= ot <= 100:
            raise Err(400, "Số task 0–1000, % đúng hạn 0–100")
        with db() as c:
            if not c.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
                raise Err(404, "Không có người dùng này")
            c.execute("INSERT INTO goals(user_id,month,tasks_target,ontime_target) VALUES(?,?,?,?) "
                      "ON CONFLICT(user_id,month) DO UPDATE SET tasks_target=excluded.tasks_target,ontime_target=excluded.ontime_target", (uid, month, tt, ot))
            if uid != me["id"]:
                # đặt lại nhiều lần trong khi người nhận chưa đọc: giữ một thông báo mới nhất
                c.execute("DELETE FROM notifications WHERE user_id=? AND kind='goal' AND is_read=0 AND text LIKE ?", (uid, f"%tháng {month[5:]}/{month[:4]}%"))
                self.notify(c, uid, "goal", f"{me['name']} đặt mục tiêu tháng {month[5:]}/{month[:4]} cho bạn: {tt} task, đúng hạn từ {ot}%", "#/")
            r = c.execute("SELECT * FROM goals WHERE user_id=? AND month=?", (uid, month)).fetchone()
        return self.send_json(dict(r))

    def list_comments(self, me):
        tid = self.qs("task_id")
        if not tid.isdigit():
            raise Err(400, "Thiếu task_id")
        with db() as c:
            self.task_visible(c, me, int(tid))
            rows = c.execute("SELECT * FROM comments WHERE task_id=? ORDER BY id", (int(tid),)).fetchall()
        return self.send_json([dict(r, mentions=json.loads(r["mentions"])) for r in rows])

    def add_comment(self, me, d):
        body = str(d.get("body", "")).strip()[:2000]
        tid = d.get("task_id")
        if not body:
            raise Err(400, "Bình luận không được để trống")
        if isinstance(tid, bool) or not isinstance(tid, int):
            raise Err(400, "Thiếu task_id")
        with db() as c:
            t = self.task_visible(c, me, tid)
            low = body.lower()
            ments = [u["id"] for u in c.execute("SELECT id,name FROM users WHERE active=1 ORDER BY LENGTH(name) DESC")
                     if "@" + u["name"].lower() in low]
            now = time.time()
            cur = c.execute("INSERT INTO comments(task_id,user_id,body,mentions,created_at) VALUES(?,?,?,?,?)",
                            (tid, me["id"], body, json.dumps(ments), now))
            self.log(c, me, "task", tid, "comment", t["title"], {"snippet": body[:120], "mentions": ments}, t["project_id"])
            for uid in set(ments) | ({t["assignee_id"]} if t["assignee_id"] else set()):
                if uid != me["id"]:
                    self.notify(c, uid, "comment", f"{me['name']} bình luận ở “{t['title']}”: {body[:80]}", "#/tasks")
            r = c.execute("SELECT * FROM comments WHERE id=?", (cur.lastrowid,)).fetchone()
        return self.send_json(dict(r, mentions=ments), 201)

    def delete_comment(self, me, cid):
        with db() as c:
            r = c.execute("SELECT * FROM comments WHERE id=?", (cid,)).fetchone()
            if not r:
                raise Err(404, "Không tìm thấy bình luận")
            if r["user_id"] != me["id"] and me["role"] != "admin":
                raise Err(403, "Chỉ xoá được bình luận của chính bạn")
            t = c.execute("SELECT title,project_id FROM tasks WHERE id=?", (r["task_id"],)).fetchone()
            c.execute("DELETE FROM comments WHERE id=?", (cid,))
            self.log(c, me, "task", r["task_id"], "uncomment", t["title"], {"snippet": r["body"][:120]}, t["project_id"])
        return self.send_json({"ok": True})

    def list_files(self, me):
        tid, pid, cid = self.qs("task_id"), self.qs("project_id"), self.qs("client_id")
        with db() as c:
            if cid.isdigit():
                if me["role"] not in ("admin", "pm"):
                    raise Err(403, "Bạn không có quyền thực hiện")
                rows = c.execute("SELECT * FROM attachments WHERE client_id=? ORDER BY id DESC", (int(cid),)).fetchall()
            elif tid.isdigit():
                self.task_visible(c, me, int(tid))
                rows = c.execute("SELECT * FROM attachments WHERE task_id=? ORDER BY id DESC", (int(tid),)).fetchall()
            elif pid.isdigit():
                rows = c.execute("SELECT * FROM attachments WHERE project_id=? AND (kind!='contract' OR ?) ORDER BY id DESC",
                                 (int(pid), 1 if me["role"] in ("admin", "pm") else 0)).fetchall()
            else:
                raise Err(400, "Thiếu task_id hoặc project_id")
        return self.send_json([{k: r[k] for k in FILE_FIELDS} for r in rows])

    def upload(self, me):
        tid, pid, cid = self.qs("task_id"), self.qs("project_id"), self.qs("client_id")
        kind = self.qs("kind") or "file"
        if kind not in ("file", "contract"):
            raise Err(400, "kind không hợp lệ")
        if kind == "contract" and (tid or me["role"] not in ("admin", "pm")):
            raise Err(403, "Chỉ Admin hoặc PM được đính kèm hợp đồng cho dự án")
        n = self.clen()
        if n > MAX_FILE:
            left = min(n, 3 * MAX_FILE)  # đọc bỏ bớt để client nhận được thông báo lỗi
            while left > 0:
                left -= len(self.rfile.read(min(left, 1 << 20)) or b"\0" * left)
            raise Err(413, f"File quá lớn (tối đa {MAX_FILE // 1048576} MB)")
        name = "".join(ch for ch in os.path.basename(self.qs("name").replace("\\", "/")) if ch.isprintable()).strip()[:150]
        ext = Path(name).suffix.lower().lstrip(".")
        if sum(map(bool, (tid, pid, cid))) != 1 or not (tid or pid or cid).isdigit():
            raise Err(400, "Chỉ định đúng một: task_id, project_id hoặc client_id")
        if cid and (kind != "file" or me["role"] not in ("admin", "pm")):
            raise Err(403, "Chỉ Admin hoặc PM được đính file cho khách hàng")
        if not name or ext not in ALLOWED_EXT:
            raise Err(400, f"Loại file không được phép (.{ext or '?'}). Cho phép: {', '.join(sorted(ALLOWED_EXT))}")
        if n <= 0:
            raise Err(400, "File rỗng")
        meta = doc_meta(self.qs) if kind == "contract" else {}
        data = self.rfile.read(n)
        stored = secrets.token_hex(16) + "." + ext
        with db() as c:
            if tid:
                t = self.task_visible(c, me, int(tid))
                label, project_id, entity, eid = t["title"], t["project_id"], "task", int(tid)
            elif cid:
                cl = c.execute("SELECT name FROM clients WHERE id=?", (int(cid),)).fetchone()
                if not cl:
                    raise Err(404, "Không tìm thấy khách hàng")
                label, project_id, entity, eid = cl["name"], None, "client", int(cid)
            else:
                pr = c.execute("SELECT name FROM projects WHERE id=?", (int(pid),)).fetchone()
                if not pr:
                    raise Err(404, "Không tìm thấy dự án")
                label, project_id, entity, eid = pr["name"], int(pid), "project", int(pid)
            (UPLOADS / stored).write_bytes(data)
            try:
                cur = c.execute("INSERT INTO attachments(task_id,project_id,filename,stored,size,user_id,created_at,kind,"
                                "doc_type,doc_status,signed_date,doc_note,doc_title) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                (int(tid) if tid else None, int(pid) if pid else None, name, stored, n, me["id"], time.time(), kind,
                                 meta.get("doc_type", "contract"), meta.get("doc_status", "signed"), meta.get("signed_date", ""),
                                 meta.get("doc_note", ""), meta.get("doc_title", "")))
                if kind == "contract":  # không ghi tên file hợp đồng vào dòng thời gian mà nhân viên đọc được
                    self.log(c, me, entity, eid, "contract", label, {}, project_id)
                else:
                    self.log(c, me, entity, eid, "attach", label, {"filename": name, "size": n}, project_id)
            except BaseException:
                (UPLOADS / stored).unlink(missing_ok=True)
                raise
            if cid:
                c.execute("UPDATE attachments SET client_id=? WHERE id=?", (int(cid), cur.lastrowid))
            r = c.execute("SELECT * FROM attachments WHERE id=?", (cur.lastrowid,)).fetchone()
        return self.send_json({k: r[k] for k in FILE_FIELDS}, 201)

    def file_row(self, c, me, fid):
        r = c.execute("SELECT * FROM attachments WHERE id=?", (fid,)).fetchone()
        if not r or ((r["kind"] == "contract" or r["client_id"]) and me["role"] not in ("admin", "pm")):
            raise Err(404, "Không tìm thấy file")
        if r["task_id"]:
            self.task_visible(c, me, r["task_id"])
        return r

    def download(self, me, fid):
        with db() as c:
            r = self.file_row(c, me, fid)
        try:
            data = (UPLOADS / r["stored"]).read_bytes()
        except OSError:
            raise Err(404, "File không còn trên máy chủ")
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(r["filename"]))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; sandbox")
        self.end_headers()
        self.wfile.write(data)

    def edit_doc(self, me, fid):
        if me["role"] not in ("admin", "pm"):
            raise Err(403, "Chỉ Admin hoặc PM được sửa tài liệu hợp đồng")
        d = self.body()
        with db() as c:
            r = self.file_row(c, me, fid)
            if r["kind"] != "contract" or not r["project_id"]:
                raise Err(400, "Chỉ sửa được thông tin tài liệu hợp đồng của dự án")
            m = doc_meta(lambda k: str(d[k]) if k in d and d[k] is not None else r[k])
            c.execute("UPDATE attachments SET doc_type=?,doc_status=?,signed_date=?,doc_note=?,doc_title=? WHERE id=?",
                      (m["doc_type"], m["doc_status"], m["signed_date"], m["doc_note"], m["doc_title"], fid))
            pr = c.execute("SELECT name FROM projects WHERE id=?", (r["project_id"],)).fetchone()
            self.log(c, me, "project", r["project_id"], "contract", pr["name"], {}, r["project_id"])
            r = c.execute("SELECT * FROM attachments WHERE id=?", (fid,)).fetchone()
        return self.send_json({k: r[k] for k in FILE_FIELDS})

    def delete_file(self, me, fid):
        with db() as c:
            r = self.file_row(c, me, fid)
            if r["user_id"] != me["id"] and me["role"] not in ("admin", "pm"):
                raise Err(403, "Chỉ xoá được file do chính bạn tải lên")
            if r["task_id"]:
                t = c.execute("SELECT title,project_id FROM tasks WHERE id=?", (r["task_id"],)).fetchone()
                ent, eid, label, pid = "task", r["task_id"], t["title"], t["project_id"]
            elif r["client_id"]:
                cl = c.execute("SELECT name FROM clients WHERE id=?", (r["client_id"],)).fetchone()
                ent, eid, label, pid = "client", r["client_id"], cl["name"], None
            else:
                pr = c.execute("SELECT name FROM projects WHERE id=?", (r["project_id"],)).fetchone()
                ent, eid, label, pid = "project", r["project_id"], pr["name"], r["project_id"]
            c.execute("DELETE FROM attachments WHERE id=?", (fid,))
            self.log(c, me, ent, eid, "detach", label, {"filename": r["filename"]}, pid)
            (UPLOADS / r["stored"]).unlink(missing_ok=True)
        return self.send_json({"ok": True})

    def activity(self, me):
        ent, eid = self.qs("entity"), self.qs("id")
        limit = min(int(self.qs("limit") or 100) if self.qs("limit").isdigit() else 100, 300)
        with db() as c:
            if ent == "task" and eid.isdigit():
                self.task_visible(c, me, int(eid))
                rows = c.execute("SELECT * FROM activity WHERE entity='task' AND entity_id=? ORDER BY id DESC LIMIT ?",
                                 (int(eid), limit)).fetchall()
            elif ent == "project" and eid.isdigit():
                # timeline dự án: chỉ sự kiện task/dự án (không gồm khách hàng, tài chính)
                rows = c.execute("SELECT * FROM activity WHERE project_id=? ORDER BY id DESC LIMIT ?", (int(eid), limit)).fetchall()
            else:
                if me["role"] != "admin":
                    raise Err(403, "Chỉ admin được xem toàn bộ lịch sử thay đổi")
                q, args = "SELECT * FROM activity WHERE 1=1", []
                if ent in ("task", "project", "client", "finance"):
                    q += " AND entity=?"; args.append(ent)
                if self.qs("before").isdigit():
                    q += " AND id<?"; args.append(int(self.qs("before")))
                rows = c.execute(q + " ORDER BY id DESC LIMIT ?", (*args, limit)).fetchall()
        return self.send_json([dict(r, detail=json.loads(r["detail"])) for r in rows])

    WORK_TYPES = ("content", "script", "design", "video_edit", "video_shoot", "photo", "retouch", "ads", "plan", "other")
    # Cấp bậc (role): admin = Giám đốc, pm = POD, staff = Nhân viên. Vai trò chuyên môn (job_role) phụ thuộc cấp bậc.
    JOB_ROLES = {"admin": (), "pm": ("pm", "account"), "staff": ("content_creator", "media", "designer", "digital", "performance")}
    REQUIRED_PROJECT = (("client_id", "khách hàng"), ("pm_id", "PM/Account phụ trách"), ("start_date", "ngày bắt đầu"),
                        ("end_date", "ngày kết thúc"), ("duration_type", "loại dự án (ngắn hạn/dài hạn)"), ("scope", "Scope of work"))

    @staticmethod
    def fin_rules(v, old):
        """Loại chi: '' = chi phí khác (vận hành, dự án), interest = lãi vay, tax = thuế. Chỉ áp dụng cho khoản chi."""
        m = {**(dict(old) if old else {}), **v}
        if m.get("kind") == "income" and m.get("exp_type"):
            raise Err(400, "Lãi vay và thuế chỉ áp dụng cho khoản chi")
        if m.get("exp_type") in ("salary", "bonus"):
            if not m.get("staff_id"):
                raise Err(400, "Chọn tên nhân viên cho khoản lương / thưởng")
        elif m.get("staff_id"):
            v["staff_id"] = None

    @staticmethod
    def recurring_rules(v, old):
        m = {**(dict(old) if old else {"pay_day": 10, "month_offset": 1}), **v}
        if old is None:
            v.setdefault("pay_day", 10)
            v["pay_day"] = v["pay_day"] or 10
            m["pay_day"], v["active"] = v["pay_day"], 1
        if m["amount"] <= 0:
            raise Err(400, "Số tiền phải lớn hơn 0")
        if m["pay_day"] != int(m["pay_day"]) or not 1 <= m["pay_day"] <= 31:
            raise Err(400, "Ngày trả phải từ 1 đến 31")
        if m["month_offset"] not in (0, 1):
            raise Err(400, "Chọn trả cho tháng này hoặc tháng trước")

    @staticmethod
    def month_rule(v):
        f = v.get("for_month")
        if f:
            try:
                date.fromisoformat(f + "-01")
            except ValueError:
                raise Err(400, "Tháng không hợp lệ")

    @staticmethod
    def checklist_rule(v):
        """Checklist của task: danh sách tối đa 30 bước {t: nội dung ≤120 ký tự, d: 0|1}."""
        if "checklist" not in v:
            return
        raw = v["checklist"] or "[]"
        try:
            items = json.loads(raw)
        except ValueError:
            raise Err(400, "Checklist không hợp lệ")
        if not isinstance(items, list) or len(items) > 30:
            raise Err(400, "Checklist tối đa 30 bước")
        out = []
        for it in items:
            if not isinstance(it, dict) or not isinstance(it.get("t"), str) or not it["t"].strip():
                raise Err(400, "Mỗi bước checklist cần có nội dung")
            out.append({"t": it["t"].strip()[:120], "d": 1 if it.get("d") else 0})
        v["checklist"] = json.dumps(out, ensure_ascii=False)

    @staticmethod
    def notify(c, uid, kind, text, link="", push=False):
        if uid:
            c.execute("INSERT INTO notifications(user_id,kind,text,link,created_at,push_state) VALUES(?,?,?,?,?,?)", (uid, kind, text[:300], link, time.time(), int(push)))

    @staticmethod
    def link_rule(v):
        """Link tài liệu ngoài (Google Docs/Sheets/Slides, Excel online, Figma…): chỉ nhận http(s), không khoảng trắng."""
        u = str(v.get("link") or "").strip()
        if u:
            pu = urlparse(u)
            if pu.scheme not in ("http", "https") or not pu.netloc or any(ch.isspace() for ch in u):
                raise Err(400, "Link phải bắt đầu bằng http:// hoặc https:// và không có khoảng trắng")
        if "link" in v:
            v["link"] = u

    @staticmethod
    def project_rules(v, old):
        """Quy trình tạo dự án: bắt buộc khách hàng, PM, timeline, loại dự án, tổng thu, Scope of work."""
        create = old is None
        m = {**(dict(old) if old else {}), **v}
        if create:
            miss = [label for k, label in H.REQUIRED_PROJECT if not m.get(k)]
            if not m.get("budget") or m["budget"] <= 0:
                miss.append("tổng thu của dự án")
            if miss:
                raise Err(400, "Thiếu thông tin bắt buộc: " + ", ".join(miss))
        else:
            for k, label in H.REQUIRED_PROJECT:
                if k in v and not v[k]:
                    raise Err(400, f"{label[0].upper() + label[1:]} không được để trống")
            if "budget" in v and v["budget"] <= 0:
                raise Err(400, "Tổng thu của dự án phải lớn hơn 0")
        if m.get("start_date") and m.get("end_date") and m["start_date"] > m["end_date"]:
            raise Err(400, "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc")
        if "scope" in v and len(v["scope"].strip()) < 20:
            raise Err(400, "Scope of work cần mô tả rõ các hạng mục (ít nhất 20 ký tự) để phân việc cho nhân viên")
        if "scope_types" in v:
            items = [x for x in v["scope_types"].split(",") if x]
            if any(x not in H.WORK_TYPES for x in items):
                raise Err(400, "Loại hình công việc trong scope không hợp lệ")
            v["scope_types"] = ",".join(x for x in H.WORK_TYPES if x in items)

    @staticmethod
    def event_rules(v, old):
        m = {**(old or {}), **v}
        if m.get("end_at") and m["end_at"] < m["start_at"]:
            raise Err(400, "Giờ kết thúc phải sau giờ bắt đầu")
        rm = m.get("remind_min", 0)
        if rm != int(rm) or not 0 <= rm <= 10080:
            raise Err(400, "Số phút nhắc phải từ 0 đến 10080")
        v["remind_min"] = int(rm)
        if "done" in v:
            v["done"] = 1 if v["done"] else 0
        if old is None or "start_at" in v or "remind_min" in v:
            v["reminded"] = 0

    @staticmethod
    def client_rules(c, v, old, rid):
        """Quy tắc pipeline: lý do bắt buộc, xác suất 0-100, email hợp lệ, chống trùng."""
        m = {**(old or {}), **v}
        stage = m.get("stage", "prospect")
        if stage == "negotiating" and not m.get("wait_reason"):
            raise Err(400, "Cần ghi lý do đang chờ chốt")
        if stage == "lost" and not m.get("lost_reason"):
            raise Err(400, "Cần ghi lý do không chốt")
        if not 0 <= m.get("win_prob", 0) <= 100:
            raise Err(400, "Xác suất chốt phải từ 0 đến 100")
        if m.get("email") and "@" not in m["email"]:
            raise Err(400, "Email không hợp lệ")
        web = str(m.get("website") or "").strip()
        if web:
            if "://" not in web:
                web = "https://" + web
            try:
                pu = urlparse(web)
                host = pu.hostname or ""
                port_ok = pu.port is None or 0 < pu.port < 65536
            except ValueError:
                host, port_ok = "", False
            if pu.scheme not in ("http", "https") or "." not in host or not port_ok or any(ch.isspace() for ch in web) \
                    or not all(ch.isalnum() or ch in ".-" for ch in host):
                raise Err(400, "Website không hợp lệ")
            v["website"] = web
        if m.get("tax_code") and not all(ch.isdigit() or ch == "-" for ch in m["tax_code"]):
            raise Err(400, "Mã số thuế chỉ gồm chữ số và dấu gạch ngang")
        if stage != "negotiating":
            v["wait_reason"] = ""
        if stage != "lost":
            v["lost_reason"] = ""
        if old is None or any(k in v for k in ("name", "email", "phone")):
            dup = find_dup(c, m, rid)
            if dup:
                raise Err(409, f"Trùng với khách hàng đã có: {dup}")

    def import_clients(self, me, text):
        text = text.lstrip("﻿")
        if not text.strip():
            raise Err(400, "File trống")
        first = text.splitlines()[0]
        delim = max(",;\t", key=first.count)
        rows = list(csv.reader(io.StringIO(text), delimiter=delim))
        if len(rows) > 501:
            raise Err(400, "Tối đa 500 khách mỗi lần nhập")
        cols = [CSV_ALIASES.get(unicodedata.normalize("NFC", h).strip().lower()) for h in rows[0]]
        if "name" not in cols:
            raise Err(400, "File cần có cột Tên (Tên, Tên khách hàng hoặc Công ty)")
        added, skipped = 0, []
        spec = {k: T["clients"]["f"][k] for k in ("name", "contact", "email", "phone", "source", "need", "note",
                                                   "expected_value", "next_contact", "boss_name", "industry", "province",
                                                   "address", "website", "tax_code")}
        for line, row in enumerate(rows[1:], start=2):
            if not any(x.strip() for x in row):
                continue
            d = {}
            for k, val in zip(cols, row):
                if k and val.strip():
                    d[k] = val.strip()
            label = d.get("name", "(không tên)")
            try:
                if "expected_value" in d:
                    digits_only = "".join(ch for ch in d["expected_value"] if ch.isdigit())
                    if not digits_only:
                        raise Err(400, "Giá trị dự kiến phải là số")
                    d["expected_value"] = digits_only
                if "next_contact" in d and "/" in d["next_contact"]:
                    parts = d["next_contact"].split("/")
                    if len(parts) != 3:
                        raise Err(400, "Ngày liên hệ sai định dạng")
                    d["next_contact"] = f"{parts[2]}-{parts[1].zfill(2)}-{parts[0].zfill(2)}"
                with db() as c:
                    v = clean(c, spec, d, True)
                    v.update(stage="prospect", owner_id=me["id"], wait_reason="", lost_reason="", win_prob=0)
                    self.client_rules(c, v, None, None)
                    now = time.time()
                    v["created_at"] = v["updated_at"] = now
                    c.execute(f"INSERT INTO clients({','.join(v)}) VALUES({','.join('?'*len(v))})", tuple(v.values()))
                added += 1
            except Err as e:
                skipped.append({"line": line, "name": label, "reason": e.msg})
        return {"added": added, "skipped": skipped}

    @staticmethod
    def check_task_project(c, v):
        if v.get("task_id"):
            t = c.execute("SELECT project_id FROM tasks WHERE id=?", (v["task_id"],)).fetchone()
            if t["project_id"] != v["project_id"]:
                raise Err(400, "Task không thuộc dự án đã chọn")

    @staticmethod
    def task_blocked(v, old, now):
        if v.get("status") == "todo" or (not old and "status" not in v):  # đã bỏ trạng thái "Cần làm": việc mới/được đặt "todo" thì là "Đang làm"
            v["status"] = "doing"
        status = v.get("status", old["status"] if old else "doing")
        reason = v.get("blocked_reason", old["blocked_reason"] if old else "")
        m = {**(dict(old) if old else {}), **v}
        if m.get("start_date") and m.get("due_date") and m["start_date"] > m["due_date"]:
            raise Err(400, "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc")
        if status == "done":
            if not old or old["status"] != "done":
                v["completed_at"] = now
        else:
            v["completed_at"] = None
        if status == "blocked":
            if not reason:
                raise Err(400, "Cần ghi lý do bị nghẽn")
            v["blocked_reason"] = reason
            if not old or old["status"] != "blocked":
                v["blocked_since"] = now
        else:
            v["blocked_reason"], v["blocked_since"] = "", None


def backup(dest_dir, keep=14):
    """Sao lưu an toàn khi server đang chạy: ảnh chụp CSDL + thư mục uploads -> một file .zip."""
    import shutil, tempfile, zipfile
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    name = dest / f"inner-agency-backup-{datetime.now(VN):%Y%m%d-%H%M%S}.zip"
    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp) / "data.db"
        src = sqlite3.connect(DB_PATH)
        out = sqlite3.connect(snap)
        src.backup(out)
        out.close(); src.close()
        with zipfile.ZipFile(name, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(snap, "data.db")
            if UPLOADS.exists():
                for f in UPLOADS.iterdir():
                    if f.is_file():
                        z.write(f, "uploads/" + f.name)
    olds = sorted(dest.glob("inner-agency-backup-*.zip"))[:-keep] if keep else []
    for f in olds:
        f.unlink()
    return name


if __name__ == "__main__":
    if "--backup" in sys.argv:
        i = sys.argv.index("--backup")
        print("Đã sao lưu:", backup(sys.argv[i + 1] if len(sys.argv) > i + 1 else ROOT / "backups"))
        sys.exit(0)
    init_db()
    UPLOADS.mkdir(parents=True, exist_ok=True)
    if not os.environ.get("NO_SCHEDULER"):
        threading.Thread(target=scheduler_loop, daemon=True).start()
    if TG_TOKEN and not TG_POLL:
        print("TELEGRAM_POLL=0: app chỉ gửi tin Telegram, không nghe tin đến (liên kết bằng Chat ID trong mục Nhắc Telegram).", flush=True)
    elif TG_TOKEN:
        threading.Thread(target=tg_poll_loop, daemon=True).start()
    else:
        print("Chưa đặt TELEGRAM_BOT_TOKEN: bản nhắc chỉ hiện trong ứng dụng (mục Hôm nay).", flush=True)
    print("Dừng server: nhấn Ctrl+C trong cửa sổ này.", flush=True)
    print(f"Mở trình duyệt tại  http://{'localhost' if HOST in ('127.0.0.1','0.0.0.0') else HOST}:{PORT}  (đừng bấm đúp file index.html)", flush=True)
    print(f"MÃ CÔNG TY để đăng ký (tối đa {MAX_USERS} người, người đầu tiên là admin): {team_code()}", flush=True)
    try:
        srv = ThreadingHTTPServer((HOST, PORT), H)
    except OSError as e:
        sys.exit(f"Không mở được cổng {PORT}: {e.strerror}. Cổng đang được dùng? Thử PORT=8001 python3 server.py")
    srv.serve_forever()
